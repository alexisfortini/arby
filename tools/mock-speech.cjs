// Browser-only fixture. Only final text reaches the real chat endpoint.
module.exports=async function mockSpeech(page){
  await page.addInitScript(()=>{
    if (location.search.includes('noSpeech')) {
      for (const key of ['SpeechRecognition','webkitSpeechRecognition']) {
        Object.defineProperty(window,key,{configurable:true,value:undefined})
      }
      return
    }
    window.voiceTest = {started:0,stopped:0,played:[],canceled:0};
    const state=window.voiceTest;
    state.finishReply=()=>{
      for(let n=0;state.speaking && n<20;n++){
        const current=state.speaking
        state.speaking=null
        current.onend()
      }
    }
    Object.defineProperty(window,'SpeechRecognition',{configurable:true,value:class {
      start(){state.started++;state.active=this;this.onstart()}
      stop(){this.onend()}
      abort(){state.stopped++;this.onerror({error:'aborted'});this.onend()}
    }})
    Object.defineProperty(window,'SpeechSynthesisUtterance',{configurable:true,value:class {
      constructor(text){this.text=text}
    }})
    Object.defineProperty(window,'speechSynthesis',{configurable:true,value:{
      speak(u){state.played.push(u);state.speaking=u},
      cancel(){state.canceled++;state.speaking?.onend();state.speaking=null}
    }})
  })
  return text=>page.evaluate(text=>{
    const row=[{transcript:text}]
    row.isFinal=true
    voiceTest.active.onresult({results:[row]})
  },text)
}
