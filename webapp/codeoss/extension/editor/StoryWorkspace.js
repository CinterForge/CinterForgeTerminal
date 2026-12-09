/* Story-oriented navigation over existing source files and preview editors. */
(function(C){
    'use strict';
    const vscode=C.vscode;
    C.registerStoryWorkspace=function(context,openPreview,openSite,openPath){
        const changed=new vscode.EventEmitter();
        let state=null, loading=null;
        const file=path=>vscode.Uri.from({scheme:'cinterforge',path});
        const node=(label,icon,command,children=[],source=null)=>({label,icon,command,children,source});
        const cmd=(command,...args)=>({command,title:command,arguments:args});
        const sourceNode=(label,path)=>node(label,'file-code',cmd('cinterforge.storySource',path));
        const previewNode=(label,path)=>/\.(gltf|glb|svg|png|jpg|jpeg|webp|gif|html?|schem|ogg|mp3|pdf|csv|tsv|tab|json|ni|rive|docx|md|markdown)$/i.test(path)?node(label,'file',cmd('cinterforge.previewFile',file(path),true,true),[],path):sourceNode(label,path);
        function siteNode(label,group,identity,source,resources=[]){
            const children=[...(source?[sourceNode('Source',source)]:[]),...resources.map(r=>previewNode(r.name,r.path))];
            return node(label,identity?'symbol-object':'folder',cmd('cinterforge.storySite',label,group,identity,source),children,source);
        }
        function nodes(){
            if(!state?.current)return [];
            const {name,files,groups}=state.current;
            const src=state.sources||[];
            const story=node('Story','book',src.length===1?cmd('cinterforge.previewFile',file(src[0]),true,true):null,src.map(p=>sourceNode(p.split('/').pop(),p)),src.length===1?src[0]:null);
            const entries=[story];
            for(const [key,label,icon] of [['world','World','globe'],['layout','Layout','map']]){
                if(files[key])entries.push(node(label,icon,key==='world'?cmd('cinterforge.storySite','World','home',null,files[key]):cmd('cinterforge.previewFile',file(files[key]),true,true),[sourceNode('Source',files[key])],files[key]));
            }
            for(const [group,label] of [['people','People'],['places','Places'],['things','Things']]){
                if(!files[group])continue;
                const parent=siteNode(label,group,null,files[group]);
                parent.children.push(...(groups[group]||[]).map(r=>siteNode(r.name,group,r.id,r.source,r.resources)));
                entries.push(parent);
            }
            for(const [key,label,icon] of [['walkthrough','Walkthrough','list-ordered'],['validation','Validation','checklist']]){
                if(files[key])entries.push(node(label,icon,cmd('cinterforge.storyPath',label,key,files[key],files.layout),[sourceNode('Source',files[key])],files[key]));
            }
            const website=node('Website','folder',null,files.website?[sourceNode('Settings',files.website)]:[]);
            if(state.current.site)website.directory='/Site';
            entries.push(website);
            return [node(name,'book',null,entries)];
        }
        async function refresh(){
            if(loading)return loading;
            loading=(async()=>{state=await C.request('/code/command',{operation:'story-workspace'});changed.fire();})().finally(()=>{loading=null;});
            return loading;
        }
        const report=error=>vscode.window.showErrorMessage('Story workspace: '+String(error.message||error));
        const provider={onDidChangeTreeData:changed.event,getChildren:async n=>{if(n){if(!n.directory)return n.children;const members=await vscode.workspace.fs.readDirectory(file(n.directory));return [...n.children,...members.filter(([name])=>name!=='.DS_Store'&&name!=='__MACOSX'&&!name.startsWith('._')).map(([name,type])=>{const path=n.directory+'/'+name;if(type&vscode.FileType.Directory){const child=node(name,'folder',null);child.directory=path;return child;}return previewNode(name,path);})];}if(!state)await refresh();return nodes();},getTreeItem:n=>{
            const item=new vscode.TreeItem(n.label,(n.directory||n.children.length)?(n.command?vscode.TreeItemCollapsibleState.Collapsed:vscode.TreeItemCollapsibleState.Expanded):vscode.TreeItemCollapsibleState.None);
            item.iconPath=new vscode.ThemeIcon(n.icon);item.command=n.command||undefined;item.contextValue=n.source?'storySource':'storyNode';return item;
        }};
        context.subscriptions.push(changed,vscode.window.registerTreeDataProvider('cinterforge.storyWorkspace',provider),
            vscode.commands.registerCommand('cinterforge.storyWorkspace.refresh',()=>refresh().catch(report)),
            vscode.commands.registerCommand('cinterforge.storySource',async arg=>{try{const path=typeof arg==='string'?arg:arg?.source;if(!path)throw new Error('No authored source for this entry');await vscode.window.showTextDocument(await vscode.workspace.openTextDocument(file(path)),{preview:false});}catch(e){report(e);}}),
            vscode.commands.registerCommand('cinterforge.storyPath',async(label,kind,sourcePath,layoutPath)=>{try{if(!layoutPath)throw new Error('Create layout.json to preview a Story Path');let sources=state?.sources||[];const source=sources.length===1?sources[0]:await vscode.window.showQuickPick(sources);if(!source)return;await openPath({label,kind,sourcePath,layoutPath,source:source.slice(1)});}catch(e){report(e);}}),
            vscode.commands.registerCommand('cinterforge.storySite',async(label,group,identity,source)=>{try{let selected=state?.sources||[];if(selected.length>1){const choice=await vscode.window.showQuickPick(selected);if(!choice)return;selected=[choice];}await openSite({label,group,entity:identity,sourcePath:source,source:selected[0]?.slice(1)});}catch(e){report(e);}}),
            vscode.workspace.onDidSaveTextDocument(doc=>{if(doc.uri.scheme==='cinterforge'&&/\.json$/i.test(doc.uri.path))void refresh().catch(report);}),
            vscode.workspace.onDidCreateFiles(()=>void refresh().catch(report)),
            vscode.workspace.onDidDeleteFiles(()=>void refresh().catch(report)),
            vscode.workspace.onDidRenameFiles(()=>void refresh().catch(report)));
    };
})(globalThis.CinterForgeCode);
