(()=>{
  const studio=$('#studio'), draft=$('#draft'), slug=$('#slug'), feedback=$('#feedback');
  let files, active, initial, busy=false, serial=0;
  const template=name=>'---\nname: '+name+'\ndescription: \n---\n\n';
  const changed=()=>initial!==undefined && (draft.value!==initial||slug.value!==active.name);
  const discard=()=>!busy&&(!changed()||confirm('放弃尚未保存的修改？'));
  function report(text,cls=''){
    feedback.className=cls;
    feedback.textContent=text;
  }
  function update(){
    $('#counter').textContent=draft.value.length+' 字符';
    $('#dirty').textContent=changed()?'未保存':'';
    $('#saveConfig').disabled=busy||!changed()||!!active.blocked;
    $('#validate').disabled=busy||!!active.blocked;
    $('#undo').disabled=busy;
    draft.readOnly=busy||!!active.blocked;
    slug.disabled=busy;
  }
  function edit(){
    $('#rendered').hidden=true;
    draft.hidden=false;
    $('#source').classList.add('selected');
    $('#preview').classList.remove('selected');
  }
  function list(){
    const buttons=files.skills.map(skill=>{
      const row=button('',()=>{if(discard())show(skill)},'');
      row.classList.toggle('invalid',!!skill.errors.length);
      row.classList.toggle('selected',skill===active);
      row.append(el('strong','',skill.name),el('small','',skill.errors[0]||skill.description));
      return row;
    });
    $('#skillList').replaceChildren(...buttons);
    if(mobile.matches)$('#skillList .selected')?.scrollIntoView({block:'nearest',inline:'nearest'});
  }
  function show(file){
    serial++;
    active=file;
    const rules=file.kind==='rules';
    $('#tabSkills').classList.toggle('selected',!rules);
    $('#tabRules').classList.toggle('selected',rules);
    $('#catalog').hidden=rules;
    $('#slugRow').hidden=!file.fresh;
    $('#undo').hidden=!file.backup;
    $('#filename').textContent=rules?'AGENTS.md':file.fresh?'新建技能':file.name+' / SKILL.md';
    $('#explain').textContent=rules?'设置身份、语言和工作规则。保存后，所有会话从下一轮开始使用。':
      '用 description 说明触发条件，在第二个 --- 下方编写执行步骤。';
    $('#validate').textContent=rules?'检查指令':'检查技能';
    slug.value=file.name;
    draft.value=file.content;
    initial=draft.value;
    edit();
    list();
    report(file.errors.join('\n'),file.errors.length?'problem':'');
    update();
    if(file.fresh)slug.focus();
  }
  function newFile(){
    show({kind:'skill',name:'',content:template(''),revision:null,errors:[],fresh:true});
  }
  function chooseSkills(){
    if(files.skills.length)show(files.skills[0]);
    else newFile();
  }
  async function open(rules){
    if(locked())return;
    try{
      files=await api('editor');
      studio.showModal();
      if(rules)show(files.rules);else chooseSkills();
    }catch(e){toast(e.message)}
  }
  function payload(){
    return {kind:active.kind,name:slug.value,revision:active.revision,content:draft.value};
  }
  function typing(){
    serial++;report('');edit();update();
  }
  draft.oninput=typing;
  slug.oninput=()=>{
    draft.value=draft.value.replace(/^(---\nname: )[^\n]*/,(_,prefix)=>prefix+JSON.stringify(slug.value));
    typing();
  };
  async function check(preview=false){
    const token=++serial;
    try{
      const result=await api('editor/check',payload());
      if(token!==serial)return false;
      if(preview){
        $('#rendered').innerHTML=result.html;
        $('#rendered').hidden=false;
        draft.hidden=true;
        $('#source').classList.remove('selected');
        $('#preview').classList.add('selected');
      }
      const valid=!result.errors.length;
      report(valid?'格式检查通过。未执行技能或调用模型。':result.errors.join('\n'),valid?'good':'problem');
      return valid;
    }catch(e){if(token===serial)report(e.message,'problem');return false}
  }
  async function save(){
    if(busy||!changed()||active.blocked)return;
    busy=true;update();
    try{
      if(!await check())return;
      const saved=await api('editor',payload(),'PUT');
      if(active.kind==='rules')files.rules=saved;
      else if(active.fresh)files.skills.unshift(saved);
      else files.skills[files.skills.indexOf(active)]=saved;
      show(saved);
      report('已保存，下一轮对话生效。','good');
    }catch(e){report(e.message,'problem')}
    finally{busy=false;update()}
  }
  $('#undo').onclick=async()=>{
    if(!discard())return;
    busy=true;update();
    try{
      const result=await api('editor/previous',payload());
      draft.value=result.content;typing();
      report('已载入上一版，确认内容后点击保存。');
    }catch(e){report(e.message,'problem')}
    finally{busy=false;update()}
  };
  $('#audit').onclick=async()=>{
    if(busy)return;
    busy=true;update();
    try{
      const latest=await api('editor');
      const invalid=latest.skills.filter(s=>s.errors.length);
      if(!active.fresh&&!changed()){
        const reloaded=latest.skills.find(s=>s.name===active.name);
        files.skills=latest.skills;
        if(reloaded)show(reloaded);
        else chooseSkills();
      }else{
        files.skills=latest.skills.map(s=>s.name===active.name?active:s);
      }
      list();
      report('磁盘上的 '+latest.skills.length+' 个技能，'+invalid.length+' 个需修正。未包含未保存的草稿。'+
        invalid.map(s=>'\n'+s.name+' · '+s.errors.join(' ')).join(''),invalid.length?'problem':'good');
    }catch(e){report(e.message,'problem')}
    finally{busy=false;update()}
  };
  $('#skills').onclick=()=>open(false);
  $('#rules').onclick=()=>open(true);
  $('#tabSkills').onclick=()=>{if(active.kind!=='skill'&&discard())chooseSkills()};
  $('#tabRules').onclick=()=>{if(active.kind!=='rules'&&discard())show(files.rules)};
  $('#addSkill').onclick=()=>{if(discard())newFile()};
  $('#validate').onclick=()=>check();
  $('#saveConfig').onclick=save;
  $('#preview').onclick=()=>{if(!busy)check(true)};
  $('#source').onclick=edit;
  $('#closeStudio').onclick=()=>{if(discard())studio.close()};
  studio.oncancel=e=>{if(!discard())e.preventDefault()};
  studio.onkeydown=e=>{
    if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='s'){e.preventDefault();save()}
  };
  window.addEventListener('beforeunload',e=>{
    if(studio.open&&changed()){e.preventDefault();e.returnValue=''}
  });
})();
