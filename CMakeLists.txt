# CINTERFORGE SOURCE HEADER — CMakeLists.txt
# PURPOSE: Defines native C++ libraries, CLI executables and the single cross-platform Application Shell from Setup-provisioned WebView dependencies.
# OWNERSHIP: This authored source is part of one canonical Terminal runtime.
# STARTUP: Called or loaded by the existing lifecycle/entry point; no
#          hidden dependency provisioning or alternate VM is allowed.
# SHUTDOWN: Release only resources explicitly owned by this component.
# CALLERS: Preserve existing APIs, filenames, CLI flags and data formats.
# TARGETS: CinterForgePythonHost (static/shared), application shell, native executable and existing smoke CLIs; links only pinned WebView when enabled.
# MAINTENANCE: Keep generated outputs in sibling Builds or the actual
# Steam library; do not change Lagomorph timings, user assets or guest
# readiness without tracing their real callers and failure boundaries.
cmake_minimum_required(VERSION 3.16)
project(CinterForgePythonHost VERSION 0.3.0 LANGUAGES CXX)

# Both libraries have identical APIs. The shared variant exposes a stable C
# interface for Swift, Windows programs and other C-compatible consumers.
add_library(CinterForgePythonHost STATIC app/src/support/CinterPythonHost.cpp app/src/support/CinterPythonHostC.cpp)
add_library(CinterForgePythonHostShared SHARED app/src/support/CinterPythonHost.cpp app/src/support/CinterPythonHostC.cpp)
set_target_properties(CinterForgePythonHostShared PROPERTIES OUTPUT_NAME CinterForgePythonHost)
foreach(target CinterForgePythonHost CinterForgePythonHostShared)
    target_compile_features(${target} PUBLIC cxx_std_17)
    target_include_directories(${target} PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/app/include")
endforeach()
target_compile_definitions(CinterForgePythonHostShared PRIVATE CPH_BUILD_SHARED)
target_compile_definitions(CinterForgePythonHost PUBLIC CPH_BUILD_STATIC)
if(WIN32)
    set_target_properties(CinterForgePythonHost PROPERTIES OUTPUT_NAME CinterForgePythonHostStatic)
    # Windows-GNU defaults SHARED_LIBRARY_PREFIX to "lib".  The ctypes loader,
    # Windows cross-build and retail installer all require the native DLL to be
    # named CinterForgePythonHost.dll (without changing its GNU import library).
    set_target_properties(CinterForgePythonHostShared PROPERTIES PREFIX "")
endif()

# Network discovery is optional. No Bonjour SDK or Avahi dependency is needed:
# this module uses the standardized IPv4 mDNS/DNS-SD wire protocol directly.
option(CPH_ENABLE_ZEROCONF "Build optional mDNS/DNS-SD discovery API" ON)
if(CPH_ENABLE_ZEROCONF)
    foreach(target CinterForgePythonHost CinterForgePythonHostShared)
        target_sources(${target} PRIVATE app/src/support/CinterZeroconf.cpp)
        target_compile_definitions(${target} PUBLIC CPH_HAS_ZEROCONF=1)
        if(WIN32)
            target_link_libraries(${target} PUBLIC ws2_32)
        endif()
    endforeach()
    add_executable(cinter-zeroconf-smoke app/src/tests/zeroconf_smoke.cpp)
    target_link_libraries(cinter-zeroconf-smoke PRIVATE CinterForgePythonHost)
    # Same implementation, a production CLI for advertisement and discovery.
    add_executable(cinter-zeroconf app/src/tests/zeroconf_smoke.cpp)
    target_link_libraries(cinter-zeroconf PRIVATE CinterForgePythonHost)
endif()

# The full Application Shell is a single shared C++ source implementation on
# every target. The small webview wrapper uses each OS browser engine; source
# and SDK dependencies are pinned/provisioned under native Toolchains, not here.
option(CPH_BUILD_APPLICATION_SHELL "Build CinterForgeTerminal with webview/webview" OFF)
if(CPH_BUILD_APPLICATION_SHELL)
    if(NOT CPH_WEBVIEW_SOURCE_DIR OR NOT EXISTS "${CPH_WEBVIEW_SOURCE_DIR}/CMakeLists.txt")
        message(FATAL_ERROR "CinterForgeTerminal requires pinned webview source under CinterForge/Toolchains; set CPH_WEBVIEW_SOURCE_DIR")
    endif()
    if(NOT CPH_TOOLCHAINS_ROOT OR NOT IS_DIRECTORY "${CPH_TOOLCHAINS_ROOT}")
        message(FATAL_ERROR "Set CPH_TOOLCHAINS_ROOT to the native CinterForge Toolchains directory")
    endif()
    get_filename_component(_cph_toolchains "${CPH_TOOLCHAINS_ROOT}" REALPATH)
    get_filename_component(_cph_webview_source "${CPH_WEBVIEW_SOURCE_DIR}" REALPATH)
    if(NOT "${_cph_webview_source}" STREQUAL "${_cph_toolchains}/WebView/0.12.0/source")
        message(FATAL_ERROR "WebView source must be the Setup-provisioned Toolchains/WebView/0.12.0/source directory")
    endif()
    # Use the exact upstream CMake consumer contract everywhere: one library,
    # one shared C++ shell and bridge, native browser engine per platform.
    # The SDK source is staged during Setup; builds must not fetch dependencies.
    if(WIN32)
        if(NOT MSWebView2_ROOT OR NOT EXISTS "${MSWebView2_ROOT}/build/native/include/WebView2.h")
            message(FATAL_ERROR "WebView2 headers must be staged in Builds during Setup; set MSWebView2_ROOT")
        endif()
        # webview/webview 0.12.0's built-in loader ignores the documented
        # WEBVIEW2_BROWSER_EXECUTABLE_FOLDER override. Our packaged Windows
        # application intentionally uses a Fixed Version browser, so it MUST
        # ship Microsoft's official x64 WebView2Loader.dll from the same SDK.
        # Keep upstream library and pinned SDK; do not fetch during Build.
        set(_cinter_webview2_loader "${MSWebView2_ROOT}/build/native/x64/WebView2Loader.dll")
        if(NOT EXISTS "${_cinter_webview2_loader}")
            message(FATAL_ERROR "Pinned Microsoft WebView2Loader.dll missing from Setup SDK: ${_cinter_webview2_loader}; rerun Setup")
        endif()
        # Keep upstream's built-in SDK header integration; the official DLL,
        # when present, is preferred by upstream's runtime loader.
    endif()
    # WebView embeds with this option OFF by default. MinGW needs its own
    # EventToken.h compatibility header when compiling Microsoft WebView2.h
    # on a case-sensitive Linux filesystem. Reuse upstream's header unchanged.
    if(WIN32 AND (MINGW OR CMAKE_CXX_COMPILER_ID STREQUAL "GNU"))
        if(NOT EXISTS "${_cph_webview_source}/compatibility/mingw/include/EventToken.h")
            message(FATAL_ERROR "Pinned WebView MinGW EventToken.h compatibility header is missing")
        endif()
        set(WEBVIEW_USE_COMPAT_MINGW ON CACHE BOOL "Use upstream WebView MinGW compatibility headers" FORCE)
    endif()
    set(WEBVIEW_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
    set(WEBVIEW_BUILD_TESTS OFF CACHE BOOL "" FORCE)
    set(WEBVIEW_BUILD_DOCS OFF CACHE BOOL "" FORCE)
    add_subdirectory("${_cph_webview_source}" "${CMAKE_CURRENT_BINARY_DIR}/webview" EXCLUDE_FROM_ALL)
    # Native Cocoa menu and WebView shell both require Objective-C++ on macOS.
    if(APPLE)
        enable_language(OBJCXX)
        set_source_files_properties(
            app/src/CinterForgeTerminal.cpp
            app/src/CinterForgePlatformMenus.cpp
            PROPERTIES LANGUAGE OBJCXX)
    endif()
    add_library(CinterForgeApplicationShell STATIC
        app/src/CinterForgeTerminal.cpp
        app/src/CinterForgePlatformMenus.cpp
        app/src/CinterForgeApplicationPaths.cpp
        app/src/CinterForgePythonServiceHandshake.cpp)
    if(APPLE)
        target_link_libraries(CinterForgeApplicationShell PUBLIC "-framework Cocoa")
    endif()
    # Embed the authored startup artwork in the existing native executable.
    # No runtime file lookup, Python, browser, or new third-party dependency.
    set(_cinter_splash "${CMAKE_CURRENT_SOURCE_DIR}/app/build/resources/splash.png")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${_cinter_splash}")
    file(READ "${_cinter_splash}" _cinter_splash_hex HEX)
    string(REGEX REPLACE "(..)" "0x\\1,\n" _cinter_splash_bytes "${_cinter_splash_hex}")
    file(GENERATE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/CinterStartupSplashBytes.h"
        CONTENT "#pragma once\nstatic constexpr unsigned char cinterStartupSplashBytes[] = {\n${_cinter_splash_bytes}};\n")
    target_include_directories(CinterForgeApplicationShell PRIVATE "${CMAKE_CURRENT_BINARY_DIR}")
    if(WIN32)
        target_link_libraries(CinterForgeApplicationShell PUBLIC gdiplus ole32 gdi32)
    endif()
    target_include_directories(CinterForgeApplicationShell PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/app/include")
    target_compile_features(CinterForgeApplicationShell PUBLIC cxx_std_17)
    target_link_libraries(CinterForgeApplicationShell PUBLIC CinterForgePythonHost webview::core)
    # One upstream WebView example, built unchanged for Mac, Linux and Windows.
    add_executable(cinter-bootstrap-sample app/build/terminal_bootstrap/main.cpp)
    set_target_properties(cinter-bootstrap-sample PROPERTIES OUTPUT_NAME CinterBootstrapSample)
    target_compile_features(cinter-bootstrap-sample PRIVATE cxx_std_17)
    target_link_libraries(cinter-bootstrap-sample PRIVATE webview::core)
    add_executable(cinter-terminal app/src/support/CinterTerminalMain.cpp)
    # Preserve the CMake target for existing build scripts, but ship the renamed product executable.
    set_target_properties(cinter-terminal PROPERTIES OUTPUT_NAME CinterForgeTerminal)
    if(WIN32)
        # Native GUI executable: Windows must not spawn a separate black console
        # alongside the CinterForge WebView. Child Host Python is already started
        # with CREATE_NO_WINDOW and communicates over its own pipes.
        set_target_properties(cinter-terminal PROPERTIES WIN32_EXECUTABLE TRUE)
    endif()
    target_link_libraries(cinter-terminal PRIVATE CinterForgeApplicationShell)
    if(WIN32)
        # Both product and smoke PE targets use this same single-config Ninja
        # output directory. Copy during configuration exactly once, avoiding
        # competing parallel post-build copies to the same destination.
        configure_file("${_cinter_webview2_loader}"
            "${CMAKE_CURRENT_BINARY_DIR}/WebView2Loader.dll" COPYONLY)
    endif()
    # One user-authored icon source for every platform. The PNG must be in
    # Terminal itself; never build by reaching into a sibling source checkout.
    set(_cinter_icon "${CMAKE_CURRENT_SOURCE_DIR}/app/build/resources/AppIcon.png")
    if(NOT EXISTS "${_cinter_icon}")
        message(FATAL_ERROR "Missing app/build/resources/AppIcon.png: restore the authored icon under Terminal/app/build/resources before building")
    endif()
    configure_file("${_cinter_icon}" "${CMAKE_CURRENT_BINARY_DIR}/AppIcon.png" COPYONLY)
    if(WIN32)
        enable_language(RC)
        find_package(Python3 COMPONENTS Interpreter REQUIRED)
        set(_cinter_ico "${CMAKE_CURRENT_BINARY_DIR}/AppIcon.ico")
        add_custom_command(OUTPUT "${_cinter_ico}"
            COMMAND "${Python3_EXECUTABLE}" -B -m host.mac.mac_app make-ico
                    --icon-source "${_cinter_icon}" --icon-output "${_cinter_ico}"
            DEPENDS "${_cinter_icon}" "${CMAKE_CURRENT_SOURCE_DIR}/host/mac/mac_app.py"
            WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
            VERBATIM)
        add_custom_target(cinter-terminal-icon DEPENDS "${_cinter_ico}")
        add_dependencies(cinter-terminal cinter-terminal-icon)
        set(_cinter_rc "${CMAKE_CURRENT_BINARY_DIR}/AppIcon.rc")
        file(WRITE "${_cinter_rc}" "1 ICON \"${_cinter_ico}\"\n")
        set_source_files_properties("${_cinter_rc}" PROPERTIES OBJECT_DEPENDS "${_cinter_ico}")
        target_sources(cinter-terminal PRIVATE "${_cinter_rc}")
    elseif(UNIX AND NOT APPLE)
        # A real Linux desktop launcher and taskbar icon, staged alongside the
        # built executable. Runtime GTK uses this same colocated PNG.
        file(GENERATE OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/CinterForge Terminal.desktop"
            CONTENT "[Desktop Entry]\nType=Application\nName=CinterForge Terminal\nExec=$<TARGET_FILE:cinter-terminal>\nIcon=${CMAKE_CURRENT_BINARY_DIR}/AppIcon.png\nStartupWMClass=CinterForgeTerminal\nTerminal=false\nCategories=Development;System;\n")
    endif()
endif()

add_executable(cinter-python-host-smoke app/src/tests/host_smoke.cpp)
target_link_libraries(cinter-python-host-smoke PRIVATE CinterForgePythonHost)
add_executable(cinter-python-host app/src/tests/cph_cli.cpp)
target_link_libraries(cinter-python-host PRIVATE CinterForgePythonHost)
add_executable(cinter-host-utilities-smoke app/src/tests/utilities_smoke.cpp)
target_link_libraries(cinter-host-utilities-smoke PRIVATE CinterForgePythonHost)
enable_testing()
add_test(NAME message_and_dispatch COMMAND cinter-host-utilities-smoke)
if(CPH_ENABLE_ZEROCONF)
    add_test(NAME zeroconf_local_lan COMMAND cinter-zeroconf-smoke)
endif()
