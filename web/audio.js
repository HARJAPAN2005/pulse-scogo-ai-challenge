class PCM extends AudioWorkletProcessor {
  constructor() {super(); this.block=new Int16Array(480);this.offset=0;}
  process(inputs) {
    const channel=inputs[0][0];
    if(channel) for(const sample of channel){
      this.block[this.offset++]=Math.round(Math.min(1,Math.max(-1,sample))*32767);
      if(this.offset===480){
        this.port.postMessage(this.block.buffer,[this.block.buffer]);
        this.block=new Int16Array(480);this.offset=0;
      }
    }
    return true;
  }
}
registerProcessor("pulse-pcm",PCM);
