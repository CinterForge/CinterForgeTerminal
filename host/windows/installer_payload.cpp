// CinterForge Terminal Windows installer payload owner. The MSI owns registration
// and calls these actions inside its transaction. The existing ZIP64 release is
// the only application payload. No network, subprocess, runtime bootstrap or
// application/user-data directories are involved in installation.
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#endif
#include <archive.h>
#include <archive_entry.h>
#include <rapidjson/document.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cerrno>
#include <clocale>
#include <filesystem>
#include <fstream>
#include <functional>
#include <limits>
#include <memory>
#include <unordered_map>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#include <cctype>
#include <cstdint>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <bcrypt.h>
#include <msi.h>
#include <msiquery.h>
#include <shlobj.h>
#include <io.h>
#include <fcntl.h>
#else
#include <openssl/evp.h>
#include <iostream>
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>
#endif

namespace fs = std::filesystem;
using std::string;
using Progress = std::function<void()>;
static constexpr char rootName[] = "CinterForge Terminal";
static constexpr char archiveName[] = "CinterForgeTerminal-win.zip";
static constexpr char manifestName[] = "release-manifest.json";
static constexpr char schemaName[] = "cinterforge.terminal.four-artifact-release.v1";
static constexpr uint64_t maxManifest = 64ull * 1024 * 1024;

static void require(bool ok, const string& message) {
    if (!ok) throw std::runtime_error(message);
}
static string utf8(const fs::path& p) { return p.u8string(); }
static bool validDigest(const string& s) {
    return s.size() == 64 && s.find_first_not_of("0123456789abcdef") == string::npos;
}
static string hashStream(const std::function<int(unsigned char*,size_t)>& read, const Progress& progress = {}) {
    std::array<unsigned char, 32> bytes{};
    std::array<unsigned char, 65536> buffer;
#ifdef _WIN32
    struct Hash {
        BCRYPT_ALG_HANDLE alg = nullptr; BCRYPT_HASH_HANDLE hash = nullptr;
        std::vector<unsigned char> object;
        ~Hash() { if (hash) BCryptDestroyHash(hash); if (alg) BCryptCloseAlgorithmProvider(alg, 0); }
    } ctx;
    require(BCryptOpenAlgorithmProvider(&ctx.alg, BCRYPT_SHA256_ALGORITHM, nullptr, 0) == 0, "Cannot open SHA-256");
    DWORD length = 0, returned = 0;
    require(BCryptGetProperty(ctx.alg, BCRYPT_OBJECT_LENGTH, reinterpret_cast<PUCHAR>(&length), sizeof(length), &returned, 0) == 0, "Cannot initialize SHA-256");
    ctx.object.resize(length);
    require(BCryptCreateHash(ctx.alg, &ctx.hash, ctx.object.data(), length, nullptr, 0, 0) == 0, "Cannot create SHA-256");
#else
    std::unique_ptr<EVP_MD_CTX, decltype(&EVP_MD_CTX_free)> ctx(EVP_MD_CTX_new(), EVP_MD_CTX_free);
    require(ctx && EVP_DigestInit_ex(ctx.get(), EVP_sha256(), nullptr) == 1, "Cannot create SHA-256");
#endif
    size_t blocks = 0;
    for (;;) {
        auto n = read(buffer.data(), buffer.size());
        require(n >= 0, "SHA-256 input read failed");
        if (!n) break;
        {
#ifdef _WIN32
            require(BCryptHashData(ctx.hash, buffer.data(), static_cast<ULONG>(n), 0) == 0, "SHA-256 update failed");
#else
            require(EVP_DigestUpdate(ctx.get(), buffer.data(), static_cast<size_t>(n)) == 1, "SHA-256 update failed");
#endif
            if (progress && ++blocks % 1024 == 0) progress();
        }
    }
#ifdef _WIN32
    require(BCryptFinishHash(ctx.hash, bytes.data(), static_cast<ULONG>(bytes.size()), 0) == 0, "SHA-256 finish failed");
#else
    unsigned int length = 0;
    require(EVP_DigestFinal_ex(ctx.get(), bytes.data(), &length) == 1 && length == bytes.size(), "SHA-256 finish failed");
#endif
    static const char hex[] = "0123456789abcdef";
    string result; result.reserve(64);
    for (auto b : bytes) { result += hex[b >> 4]; result += hex[b & 15]; }
    return result;
}

static string sha256(const fs::path& path, const Progress& progress = {}) {
    std::ifstream in(path, std::ios::binary);
    require(bool(in), "Cannot read " + utf8(path));
    return hashStream([&](unsigned char* buffer,size_t n) {
        in.read(reinterpret_cast<char*>(buffer),n);
        return in.bad() || (!in && !in.eof()) ? -1 : static_cast<int>(in.gcount());
    },progress);
}

// Hash and extract through the SAME open descriptor. The untrusted source
// folder can be renamed/replaced while the installer is elevated; reopening
// the pathname after checking its hash would invalidate the trust boundary.
struct Source {
    int fd = -1;
    uint64_t size = 0;
    explicit Source(const fs::path& path) {
#ifdef _WIN32
        HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                              OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, nullptr);
        require(h != INVALID_HANDLE_VALUE, "Cannot open application ZIP beside the MSI; keep both files together");
        BY_HANDLE_FILE_INFORMATION info{};
        if (!GetFileInformationByHandle(h,&info) || (info.dwFileAttributes & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DIRECTORY)) || GetFileType(h) != FILE_TYPE_DISK) {
            CloseHandle(h); throw std::runtime_error("Application ZIP must be a regular file");
        }
        size = (uint64_t(info.nFileSizeHigh) << 32) | info.nFileSizeLow;
        fd = _open_osfhandle(reinterpret_cast<intptr_t>(h), _O_RDONLY | _O_BINARY);
        if (fd < 0) CloseHandle(h);
#else
        fd = open(path.c_str(), O_RDONLY | O_NOFOLLOW);
        if (fd >= 0) {
            struct stat info{};
            if (fstat(fd,&info) || !S_ISREG(info.st_mode) || info.st_size < 0) { close(fd); fd = -1; }
            else size = static_cast<uint64_t>(info.st_size);
        }
#endif
        require(fd >= 0, "Cannot open a regular application ZIP");
    }
    ~Source() {
#ifdef _WIN32
        if (fd >= 0) _close(fd);
#else
        if (fd >= 0) close(fd);
#endif
    }
    Source(const Source&) = delete;
    Source& operator=(const Source&) = delete;
    int64_t seek(int64_t offset,int whence) {
#ifdef _WIN32
        return _lseeki64(fd,offset,whence);
#else
        return lseek(fd,offset,whence);
#endif
    }
    int readBytes(void* buffer,size_t n) {
#ifdef _WIN32
        return _read(fd,buffer,static_cast<unsigned>(n));
#else
        return static_cast<int>(read(fd,buffer,n));
#endif
    }
    void rewind() { require(seek(0,SEEK_SET)==0,"Cannot rewind application ZIP"); }
    string hash(const Progress& progress) {
        rewind();
        return hashStream([&](unsigned char* buffer,size_t n){ return readBytes(buffer,n); },progress);
    }

};

// No reparse point is ever traversed by an elevated installer action.
static bool existsSafe(const fs::path& p) {
#ifdef _WIN32
    DWORD a = GetFileAttributesW(p.c_str());
    if (a == INVALID_FILE_ATTRIBUTES) {
        DWORD e = GetLastError();
        require(e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND, "Cannot inspect " + utf8(p));
        return false;
    }
    require(!(a & FILE_ATTRIBUTE_REPARSE_POINT), "Installer refuses reparse point: " + utf8(p));
    return true;
#else
    auto status = fs::symlink_status(p);
    require(!fs::is_symlink(status), "Installer refuses symlink: " + utf8(p));
    return fs::exists(status);
#endif
}
static void safeTree(const fs::path& p) {
    if (!existsSafe(p)) return;
    require(fs::is_directory(p), "Expected directory: " + utf8(p));
    for (auto it = fs::recursive_directory_iterator(p); it != fs::recursive_directory_iterator(); ++it) {
        require(existsSafe(it->path()), "File disappeared: " + utf8(it->path()));
        require(fs::is_regular_file(it->path()) || fs::is_directory(it->path()), "Unexpected file type: " + utf8(it->path()));
    }
}
static void removeTree(const fs::path& p) {
    for (int i = 0; i < 3; ++i) {
        safeTree(p);
        std::error_code ec;
        fs::remove_all(p, ec);
        if (!ec && !existsSafe(p)) return;
        // Retry only transient owned-directory cleanup failures. Persistent
        // errors retain the rollback copy and are reported to Windows Installer.
        bool transient = ec == std::errc::directory_not_empty;
#ifdef _WIN32
        transient = transient || ec.value() == ERROR_DIR_NOT_EMPTY || ec.value() == ERROR_SHARING_VIOLATION || ec.value() == ERROR_LOCK_VIOLATION;
#endif
        if (!transient || i == 2) throw std::runtime_error("Cannot remove " + utf8(p) + ": " + ec.message());
        std::this_thread::sleep_for(std::chrono::milliseconds(150 * (i + 1)));
    }
}
static void mark(const fs::path& p) {
    std::ofstream out(p, std::ios::binary | std::ios::trunc);
    out << "CinterForge Terminal installer\n"; out.close();
    require(bool(out), "Cannot write transaction marker: " + utf8(p));
}
static bool marker(const fs::path& p) {
    if (!existsSafe(p)) return false;
    require(fs::is_regular_file(p), "Invalid transaction marker: " + utf8(p));
    std::ifstream in(p, std::ios::binary); string line; std::getline(in, line);
    require(line == "CinterForge Terminal installer", "Unrecognized transaction marker: " + utf8(p));
    return true;
}

static fs::path checkedRelative(const string& name) {
    const string prefix = string(rootName) + "/";
    require(name.compare(0, prefix.size(), prefix) == 0, "Unexpected ZIP member: " + name);
    string rel = name.substr(prefix.size());
    require(!rel.empty(), "Empty ZIP member");
    size_t start = 0;
    while (start < rel.size()) {
        size_t end = rel.find('/', start);
        if (end == string::npos) end = rel.size();
        string part = rel.substr(start, end - start);
        require(!part.empty() && part != "." && part != ".." && part.back() != '.' && part.back() != ' ' &&
            part.find_first_of("\\:*?\"<>|") == string::npos &&
            std::none_of(part.begin(), part.end(), [](unsigned char c){ return c < 32; }), "Unsafe ZIP member: " + name);
        string base = part.substr(0, part.find('.'));
        for (char& c : base) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
        require(base != "CON" && base != "PRN" && base != "AUX" && base != "NUL" &&
            !(base.size() == 4 && (base.substr(0,3) == "COM" || base.substr(0,3) == "LPT") && base[3] >= '1' && base[3] <= '9'), "Reserved ZIP member: " + name);
        if (end == rel.size()) break;
        start = end + 1;
        require(start < rel.size(), "Unexpected ZIP directory entry: " + name);
    }
    return fs::u8path(rel);
}

struct Archive {
    archive* value = archive_read_new();
    Source& source;
    std::vector<char> buffer = std::vector<char>(1024 * 1024);
    static la_ssize_t readCallback(archive* a,void* data,const void** output) {
        auto& self = *static_cast<Archive*>(data);
        *output = self.buffer.data();
        int n = self.source.readBytes(self.buffer.data(),self.buffer.size());
        if(n<0) archive_set_error(a,EIO,"ZIP read failed");
        return n;
    }
    static la_int64_t seekCallback(archive* a,void* data,la_int64_t offset,int whence) {
        auto result=static_cast<Archive*>(data)->source.seek(offset,whence);
        if(result<0) archive_set_error(a,EIO,"ZIP seek failed");
        return result;
    }
    Archive(Source& input) : source(input) {
        require(value != nullptr, "Cannot allocate ZIP reader");
        try {
            require(archive_read_support_format_zip_seekable(value) == ARCHIVE_OK, "Cannot enable ZIP64 reader");
            source.rewind();
            check(archive_read_set_callback_data(value,this), "Cannot set ZIP callback data");
            check(archive_read_set_read_callback(value,readCallback), "Cannot set ZIP read callback");
            check(archive_read_set_seek_callback(value,seekCallback), "Cannot set ZIP seek callback");
            int status = archive_read_open1(value);
            check(status, "Cannot open release ZIP");
        } catch (...) { archive_read_free(value); value = nullptr; throw; }
    }
    ~Archive() { if (value) archive_read_free(value); }
    void check(int status, const string& message) {
        if (status != ARCHIVE_OK) throw std::runtime_error(message + ": " + (archive_error_string(value) ? archive_error_string(value) : "ZIP error"));
    }
    bool next(archive_entry*& entry) {
        int status = archive_read_next_header(value, &entry);
        if (status == ARCHIVE_EOF) return false;
        // libarchive may warn when the host C locale cannot represent a
        // Unicode ZIP filename. Only that conversion warning is permissible;
        // require the original UTF-8 name and exact authenticated manifest
        // match. Windows filesystem paths are constructed from UTF-8 directly.
        if (status == ARCHIVE_WARN && entry && archive_error_string(value) &&
                string(archive_error_string(value)).find("Pathname cannot be converted from UTF-8 to current locale") != string::npos &&
                (archive_entry_pathname_utf8(entry)
#ifdef _WIN32
                || archive_entry_pathname_w(entry)
#endif
                )) return true;
        check(status, "Cannot read ZIP entry"); return true;
    }
    string name(archive_entry* entry) {
        string n;
#ifdef _WIN32
        if (const wchar_t* wide = archive_entry_pathname_w(entry)) n = fs::path(wide).u8string();
        else
#endif
        if (const char* utf = archive_entry_pathname_utf8(entry)) n = utf;
        require(!n.empty(), "Invalid UTF-8 ZIP member");
        require(archive_entry_filetype(entry) == AE_IFREG && !archive_entry_symlink(entry) && !archive_entry_hardlink(entry) && archive_entry_size_is_set(entry) && archive_entry_size(entry) >= 0,
                "ZIP member is not a regular sized file: " + n);
        return n;
    }
    string readManifest(archive_entry* entry) {
        require(static_cast<uint64_t>(archive_entry_size(entry)) <= maxManifest, "Release manifest is too large");
        string result; std::array<char, 65536> buffer;
        for (;;) {
            auto n = archive_read_data(value, buffer.data(), buffer.size());
            require(n >= 0, "Cannot read release manifest"); if (!n) break;
            require(result.size() + n <= maxManifest, "Release manifest is too large");
            result.append(buffer.data(), static_cast<size_t>(n));
        }
        require(result.size() == static_cast<uint64_t>(archive_entry_size(entry)), "Truncated release manifest");
        return result;
    }
};
struct Payload {
    fs::path zip; string digest, release; uint64_t bytes, files;
};
static void extract(const Payload& payload, const fs::path& candidate, const Progress& progress) {
    require(validDigest(payload.digest) && payload.bytes > 0 && payload.files > 0, "Invalid installer payload receipt");
    Source source(payload.zip);
    require(source.size == payload.bytes && source.hash(progress) == payload.digest, "Application ZIP checksum/length does not match this installer");
    string text;
    {
        Archive a(source); archive_entry* e = nullptr; uint64_t count = 0;
        while (a.next(e)) {
            string name = a.name(e);
            if (name == manifestName) {
                require(text.empty(), "Duplicate release manifest"); text = a.readManifest(e);
            } else { checkedRelative(name); require(++count <= payload.files, "Unexpected ZIP file count"); a.check(archive_read_data_skip(a.value), "Cannot skip ZIP member"); }
        }
        require(!text.empty() && count == payload.files, "ZIP inventory does not match installer");
    }
    rapidjson::Document doc;
    doc.Parse<rapidjson::kParseValidateEncodingFlag>(text.data(), text.size());
    require(!doc.HasParseError() && doc.IsObject(), "Invalid release manifest JSON");
    auto field = [&](const char* k, const string& expected) { return doc.HasMember(k) && doc[k].IsString() && string(doc[k].GetString(), doc[k].GetStringLength()) == expected; };
    require(field("schema", schemaName) && field("root", rootName) && field("target", "win") && field("release", payload.release) && doc.HasMember("files") && doc["files"].IsObject(), "Release manifest identity mismatch");
    const auto& files = doc["files"];
    require(files.MemberCount() == payload.files, "Release manifest file count mismatch");
    uint64_t total = 0;
    std::unordered_map<string, const rapidjson::Value*> names;
    names.reserve(files.MemberCount());
    for (auto it = files.MemberBegin(); it != files.MemberEnd(); ++it) {
        string name(it->name.GetString(), it->name.GetStringLength()); checkedRelative(name);
        const auto& row = it->value;
        require(names.emplace(name, &row).second && row.IsObject() && row.HasMember("bytes") && row["bytes"].IsUint64() && row.HasMember("sha256") && row["sha256"].IsString() && validDigest(row["sha256"].GetString()), "Invalid release manifest member: " + name);
        uint64_t size = row["bytes"].GetUint64();
        require(size <= std::numeric_limits<uint64_t>::max() - total, "Release size overflow"); total += size;
    }
    require(names.count(string(rootName) + "/CinterForge Terminal.exe") && names.count(string(rootName) + "/Terminal.cmd"), "Release lacks required launchers");
    require(total <= std::numeric_limits<uint64_t>::max() - 64ull * 1024 * 1024 && fs::space(candidate.parent_path()).available >= total + 64ull * 1024 * 1024, "Insufficient free space to extract and verify the application; previous installation is unchanged");
    require(fs::create_directory(candidate), "Candidate directory already exists");
    Archive a(source); archive_entry* e = nullptr; std::vector<char> buffer(1024 * 1024); uint64_t count = 0;
    bool manifestSeen = false;
    while (a.next(e)) {
        string name = a.name(e);
        if (name == manifestName) { require(!manifestSeen && a.readManifest(e) == text, "Manifest changed during extraction"); manifestSeen = true; continue; }
        auto found = names.find(name);
        require(found != names.end(), "Unexpected or duplicate ZIP member: " + name);
        const auto& expected = *found->second;
        names.erase(found);
        auto destination = candidate / checkedRelative(name);
        uint64_t size = expected["bytes"].GetUint64();
        require(static_cast<uint64_t>(archive_entry_size(e)) == size, "ZIP member length differs from manifest: " + name);
        fs::create_directories(destination.parent_path());
        require(!existsSafe(destination), "Colliding ZIP member: " + name);
        std::ofstream out(destination, std::ios::binary | std::ios::trunc);
        require(bool(out), "Cannot create application file: " + name);
        uint64_t written = 0; size_t blocks = 0;
        for (;;) {
            auto n = archive_read_data(a.value, buffer.data(), buffer.size());
            require(n >= 0, "ZIP decompression/CRC failure: " + name); if (!n) break;
            require(static_cast<uint64_t>(n) <= size - written, "ZIP entry exceeds manifest size: " + name);
            out.write(buffer.data(), n); require(bool(out), "Cannot write " + name); written += n;
            if (progress && ++blocks % 64 == 0) progress();
        }
        out.close(); require(bool(out) && written == size, "Incomplete extracted file: " + name);
        require(sha256(destination) == expected["sha256"].GetString(), "Extracted SHA-256 mismatch: " + name);
        ++count; if (progress && count % 128 == 0) progress();
    }
    require(names.empty() && manifestSeen && count == payload.files, "Missing release files");
    a.check(archive_read_close(a.value), "ZIP close failed");
}

// A single visible sibling transaction directory owns both the new candidate and
// the prior installation. Only same-volume directory renames change the live app.
struct Transaction {
    fs::path app, work, candidate, previous;
    explicit Transaction(fs::path target) : app(std::move(target)), work(app.parent_path() / "CinterForge Terminal Installer Transaction"), candidate(work / "Candidate"), previous(work / "Previous") {
        require(app.filename() == rootName, "Unexpected application installation directory");
        require(existsSafe(app.parent_path().parent_path()) && fs::is_directory(app.parent_path().parent_path()), "Installation parent unavailable");
        if (!existsSafe(app.parent_path())) fs::create_directory(app.parent_path());
        require(fs::is_directory(app.parent_path()), "Installation parent is not a directory");
        if (existsSafe(app)) require(fs::is_directory(app), "Application path is not a directory");
    }
    void cleanup() {
        // The committed marker must outlive the entire previous tree. A crash
        // during cleanup must never make a partly deleted backup restorable.
        removeTree(candidate); removeTree(previous);
        for (const auto& name : {"Promote", "HadPrevious"}) {
            if (marker(work / name)) fs::remove(work / name);
        }
        if (marker(work / "Committed")) fs::remove(work / "Committed");
        if (marker(work / "Owned")) fs::remove(work / "Owned");
        require(fs::is_empty(work), "Unknown installer scratch; preserving it");
        fs::remove(work);
    }
    void rollback() {
        if (!existsSafe(work)) return;
        require(fs::is_directory(work), "Invalid installer transaction directory");
        if (!marker(work / "Owned")) { require(fs::is_empty(work), "Unrecognized installer transaction; preserving it"); fs::remove(work); return; }
        if (marker(work / "Committed")) { cleanup(); return; }
        bool old = marker(work / "HadPrevious");
        bool promoted = marker(work / "Promote") && !existsSafe(candidate);
        if (existsSafe(previous)) {
            require(old, "Unexpected previous installation; preserving it");
            if (existsSafe(app)) {
                bool msiOnly = fs::is_empty(app) || (fs::is_regular_file(app / "README.md") &&
                    std::distance(fs::directory_iterator(app),fs::directory_iterator()) == 1);
                require(promoted || msiOnly, "Cannot safely restore previous installation; preserving both");
                removeTree(app);
            }
            fs::rename(previous, app);
        } else if (!old && promoted && existsSafe(app)) {
            removeTree(app);
        }
        // If HadPrevious exists but Previous does not, either it was not yet
        // moved or rollback already restored it. Never delete that live tree.
        cleanup();
    }
    void begin(bool remove, const Payload* payload, const Progress& progress) {
        rollback();  // reconcile a previous interrupted transaction before reuse
        bool old = existsSafe(app);
        if (old) {
            safeTree(app);
            if (!remove && !fs::is_empty(app)) {
                // InstallFiles has installed the small MSI-owned README, even
                // for a fresh application install. The application itself is
                // always owned by this transaction.
                bool readmeOnly = fs::is_regular_file(app / "README.md") &&
                    std::distance(fs::directory_iterator(app), fs::directory_iterator()) == 1;
                require(readmeOnly || (fs::is_regular_file(app / "CinterForge Terminal.exe") && fs::is_regular_file(app / "Terminal.cmd")), "Existing directory is not a recognized CinterForge Terminal install; preserving it");
            }
        }
        require(fs::create_directory(work), "Installer transaction is already active");
        mark(work / "Owned"); if (old) mark(work / "HadPrevious");
        if (!remove) {
            require(payload != nullptr, "Missing payload receipt"); extract(*payload, candidate, progress);
            // Preserve the MSI-owned README that InstallFiles just installed
            // (or already verified during repair), not a second ZIP payload.
            if (old && existsSafe(app / "README.md")) {
                require(fs::is_regular_file(app / "README.md"), "Unexpected installer README type");
                fs::copy_file(app / "README.md", candidate / "README.md", fs::copy_options::overwrite_existing);
            }
        }
        if (progress) progress();
        if (old) fs::rename(app, previous);
        if (!remove) { mark(work / "Promote"); fs::rename(candidate, app); }
    }
    void commit(const std::function<void(const string&)>& warn = {}) {
        if (!existsSafe(work)) return;
        require(marker(work / "Owned"), "Unknown installer transaction; preserving it");
        mark(work / "Committed");
        try { cleanup(); } catch (const std::exception& e) { if (!warn) throw; warn(e.what()); }
    }
};

#ifdef _WIN32
static std::wstring property(MSIHANDLE session, const wchar_t* name) {
    wchar_t dummy = 0; DWORD size = 0;
    UINT status = MsiGetPropertyW(session, name, &dummy, &size);
    require(status == ERROR_MORE_DATA || status == ERROR_SUCCESS, "Cannot read MSI action property");
    std::vector<wchar_t> buffer(static_cast<size_t>(size) + 1); ++size;
    require(MsiGetPropertyW(session, name, buffer.data(), &size) == ERROR_SUCCESS, "Cannot read MSI action data");
    return std::wstring(buffer.data(), size);
}
static std::vector<std::wstring> split(const std::wstring& value) {
    std::vector<std::wstring> result; size_t start = 0;
    for (;;) { size_t end = value.find(L'|', start); result.push_back(value.substr(start, end == std::wstring::npos ? end : end - start)); if (end == std::wstring::npos) break; start = end + 1; }
    return result;
}
static fs::path longPath(const fs::path& p) {
    auto s = p.lexically_normal().wstring();
    if (s.rfind(L"\\\\?\\", 0) == 0) return fs::path(s);
    if (s.rfind(L"\\\\", 0) == 0) return fs::path(L"\\\\?\\UNC\\" + s.substr(2));
    require(p.is_absolute(), "Expected an absolute installer path"); return fs::path(L"\\\\?\\" + s);
}
static fs::path installPath(std::wstring requested) {
    PWSTR base = nullptr;
    require(SUCCEEDED(SHGetKnownFolderPath(FOLDERID_ProgramFilesX64, KF_FLAG_DEFAULT, nullptr, &base)), "Cannot locate 64-bit Program Files");
    fs::path expected = fs::path(base) / L"CinterForge" / L"CinterForge Terminal"; CoTaskMemFree(base);
    while (!requested.empty() && (requested.back() == L'\\' || requested.back() == L'/')) requested.pop_back();
    require(CompareStringOrdinal(expected.c_str(), -1, requested.c_str(), -1, TRUE) == CSTR_EQUAL,
            "Installer destination must be the existing CinterForge Program Files location");
    return longPath(expected);
}
static void logMessage(MSIHANDLE h, const string& message, INSTALLMESSAGE type = INSTALLMESSAGE_INFO) {
    MSIHANDLE record = MsiCreateRecord(1);
    if (record) { auto w = fs::u8path(message).wstring(); MsiRecordSetStringW(record, 0, L"[1]"); MsiRecordSetStringW(record, 1, w.c_str()); MsiProcessMessage(h, type, record); MsiCloseHandle(record); }
}
static void poll(MSIHANDLE h) {
    MSIHANDLE record = MsiCreateRecord(3);
    if (!record) return;
    MsiRecordSetInteger(record, 1, 2); MsiRecordSetInteger(record, 2, 1);
    int result = MsiProcessMessage(h, INSTALLMESSAGE_PROGRESS, record); MsiCloseHandle(record);
    require(result != IDCANCEL && result != IDABORT, "Installation cancelled");
}
static UINT execute(MSIHANDLE h, int action) {
    try {
        auto data = split(property(h, L"CustomActionData"));
        require(!data.empty(), "Missing MSI action data");
        Transaction tx(installPath(data[0]));
        if (action == 1) {
            require(data.size() == 6, "Invalid MSI payload metadata");
            auto source = fs::path(data[1]); require(source.filename() == archiveName, "Unexpected ZIP filename");
            Payload p{longPath(source), utf8(fs::path(data[2])), utf8(fs::path(data[3])), std::stoull(data[4]), std::stoull(data[5])};
            logMessage(h, "Verifying and extracting CinterForge Terminal application ZIP; the installed app is not replaced until verification completes.");
            tx.begin(false, &p, [&]{ poll(h); });
        } else if (action == 2) { tx.begin(true, nullptr, [&]{ poll(h); }); }
        else if (action == 3) { tx.rollback(); }
        else { tx.commit([&](const string& error){ logMessage(h, "CinterForge installer: committed, backup cleanup incomplete: " + error, INSTALLMESSAGE_WARNING); }); }
        return ERROR_SUCCESS;
    } catch (const std::exception& error) {
        logMessage(h, string("CinterForge installer: ") + error.what(), INSTALLMESSAGE_ERROR);
        return ERROR_INSTALL_FAILURE;
    }
}
extern "C" __declspec(dllexport) UINT __stdcall CFValidateDestination(MSIHANDLE h) {
    try {
        auto app = installPath(property(h, L"INSTALLDIR"));
        require(existsSafe(app.parent_path().parent_path()), "Program Files unavailable");
        if (existsSafe(app.parent_path())) require(fs::is_directory(app.parent_path()), "Invalid application parent");
        if (existsSafe(app)) { require(fs::is_directory(app), "Invalid application folder"); safeTree(app); }
        return ERROR_SUCCESS;
    } catch (const std::exception& error) {
        logMessage(h, string("CinterForge installer: ") + error.what(), INSTALLMESSAGE_ERROR);
        return ERROR_INSTALL_FAILURE;
    }
}
extern "C" __declspec(dllexport) UINT __stdcall CFApplyPayload(MSIHANDLE h) { return execute(h, 1); }
extern "C" __declspec(dllexport) UINT __stdcall CFRemovePayload(MSIHANDLE h) { return execute(h, 2); }
extern "C" __declspec(dllexport) UINT __stdcall CFRollbackPayload(MSIHANDLE h) { return execute(h, 3); }
extern "C" __declspec(dllexport) UINT __stdcall CFCommitPayload(MSIHANDLE h) { return execute(h, 4); }
#else
// Reference-only harness: exercises exactly the ZIP and transaction core on a
// disposable native Linux filesystem. Not shipped and not Windows acceptance.
int main(int argc, char** argv) {
    std::setlocale(LC_CTYPE, "C.UTF-8");
    try {
        require(argc >= 3, "Expected operation and target");
        Transaction tx(fs::u8path(argv[2])); string operation = argv[1];
        if (operation == "install" || operation == "cancel") { require(argc == 8, "Expected payload receipt"); Payload p{fs::u8path(argv[3]), argv[4], argv[5], std::stoull(argv[6]), std::stoull(argv[7])}; tx.begin(false, &p, operation == "cancel" ? Progress([]{ throw std::runtime_error("Simulated cancellation"); }) : Progress{}); }
        else if (operation == "remove") tx.begin(true, nullptr, {});
        else if (operation == "rollback") tx.rollback();
        else if (operation == "commit") tx.commit();
        else throw std::runtime_error("Unknown test operation");
        return 0;
    } catch (const std::exception& error) { std::cerr << error.what() << '\n'; return 1; }
}
#endif
