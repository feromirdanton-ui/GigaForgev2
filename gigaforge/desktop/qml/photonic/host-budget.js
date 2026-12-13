/* Desktop-only safety policy. The original reference equations are unchanged. */
(function(root){
  "use strict";
  const levels=["eco","balanced","high"];
  const modes={
    eco:{fps:18,pixels:650000},
    balanced:{fps:25,pixels:1100000},
    high:{fps:30,pixels:1600000}
  };
  function create(){return {level:null,requested:null,slow:0,critical:0,fast:0,halted:false};}
  function select(state,requested,gpuFailed){
    requested=levels.includes(requested)?requested:"balanced";
    if(state.requested!==requested){state.requested=requested;state.level=requested;state.slow=state.critical=state.fast=0;}
    if(gpuFailed)state.level="eco";
    return modes[state.level];
  }
  function observe(state,ms,elapsed,active,gpuFailed){
    if(!active||state.halted||!Number.isFinite(ms)||ms<0)return state;
    const target=1000/modes[state.level].fps;
    // A long gap alone is not proof of GPU overload (e.g. minimization).
    const slow=ms>target*.85||(elapsed>target*2.5&&elapsed<350&&ms>target*.45);
    state.slow=slow?state.slow+1:0;
    state.critical=ms>100?state.critical+1:0;
    state.fast=ms<target*.40&&elapsed<target*1.6?state.fast+1:0;
    if(state.slow>=5&&state.level!=="eco"){
      state.level=levels[levels.indexOf(state.level)-1];state.slow=state.critical=state.fast=0;
    }else if(state.level==="eco"&&state.critical>=6){
      state.halted=true;
    }else if(!gpuFailed&&state.fast>=180&&levels.indexOf(state.level)<levels.indexOf(state.requested)){
      state.level=levels[levels.indexOf(state.level)+1];state.fast=state.slow=state.critical=0;
    }
    return state;
  }
  function due(now,last,mode,dirty,active){
    if(!active&&!dirty)return false;
    return last===null||now-last>=1000/mode.fps-1;
  }
  root.JubileeBudget={create,select,observe,due};
  if(typeof module!=="undefined")module.exports=root.JubileeBudget;
})(typeof globalThis!=="undefined"?globalThis:this);
