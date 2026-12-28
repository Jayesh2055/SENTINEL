import { memo, useEffect, useRef } from "react";

// Geometry and motion adapted from spirograph_logo_animation_studio.tsx.
const CIRCLE_COUNT = 24;
const ORBIT_RADIUS = 28;
const CIRCLE_RADIUS = 64;
const CENTER = 120;
const CIRCUMFERENCE = 2 * Math.PI * CIRCLE_RADIUS; // ~402.12

const BASE_CIRCLES = Array.from({ length: CIRCLE_COUNT }, (_, i) => {
  const angleDeg = i * (360 / CIRCLE_COUNT);
  const angleRad = (angleDeg * Math.PI) / 180;
  const cos = Math.cos(angleRad);
  const sin = Math.sin(angleRad);
  return {
    index: i,
    angleDeg,
    angleRad,
    cos,
    sin,
    cx: Number((CENTER + ORBIT_RADIUS * cos).toFixed(3)),
    cy: Number((CENTER + ORBIT_RADIUS * sin).toFixed(3)),
  };
});

// Morph the same SVG rings on hover. Only the hero needs a frame loop,
// and only until the rings settle back into circles.
function useTorus(ref, enabled, continuous, paused) {
  useEffect(() => {
    if (!enabled || paused) return;
    const svg = ref.current;
    const group = svg.querySelector("g");
    const rings = [...group.children];
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    let frame = 0, last = 0, phase = 0, hover = 0, target = 0;
    function animate(now) {
      const dt = last ? Math.min((now-last)/1000, .05) : 0;
      last = now;
      hover += (target-hover)*Math.min(1,dt*6);
      phase += dt*1.15*(1+hover*.65);
      group.setAttribute("transform","rotate("+phase*14+" 120 120)");
      BASE_CIRCLES.forEach((c,i)=>{
        const ring=rings[i];
        const waveA=Math.sin(phase*1.6-c.angleRad*2);
        const waveB=Math.cos(phase*1.1+c.angleRad);
        const orbit=ORBIT_RADIUS+hover*waveA*(5.5+hover*4.5);
        const x=CENTER+orbit*c.cos, y=CENTER+orbit*c.sin;
        const squeeze=.78+.22*Math.cos(phase*1.4+c.angleRad*2);
        const twist=c.angleDeg+Math.sin(phase*1.2)*(18+hover*14);
        ring.setAttribute("cx",x);
        ring.setAttribute("cy",y);
        ring.setAttribute("rx",CIRCLE_RADIUS*(1+hover*.06*(waveB-1)));
        ring.setAttribute("ry",CIRCLE_RADIUS*(1-hover*(1-squeeze)*(1+hover*.06)));
        ring.setAttribute("transform","rotate("+twist+" "+x+" "+y+")");
        ring.setAttribute("stroke-opacity",1-hover*.225*(1-waveA));
      });
      if (!target && hover<.002) reset();
      else frame=requestAnimationFrame(animate);
    }
    function reset(){
      cancelAnimationFrame(frame);
      frame=last=target=hover=0;
      rings.forEach((ring,i)=>{
        const c=BASE_CIRCLES[i];
        ring.setAttribute("cx",c.cx);
        ring.setAttribute("cy",c.cy);
        ring.setAttribute("rx",CIRCLE_RADIUS);
        ring.setAttribute("ry",CIRCLE_RADIUS);
        ring.removeAttribute("transform");
        ring.removeAttribute("stroke-opacity");
      });
    }
    function enter(e){
      if(motion.matches || e.pointerType==="touch")return;
      target=1;
      if(!frame)frame=requestAnimationFrame(animate);
    }
    function leave(){if(!continuous)target=0}
    function resume(){
      reset();
      if(continuous && !motion.matches && !document.hidden) enter({});
    }
    resume();
    const controller=new AbortController();
    const options={signal:controller.signal};
    svg.addEventListener("pointerenter",enter,options);
    svg.addEventListener("pointerleave",leave,options);
    motion.addEventListener("change",resume,options);
    document.addEventListener("visibilitychange",resume,options);
    return ()=>{controller.abort();cancelAnimationFrame(frame)};
  },[enabled,ref,continuous,paused]);
}

export default memo(function Mark({mode="bloom", paused=false}) {
  const ref=useRef(null);
  useTorus(ref,mode==="hero" || mode==="vortex",mode==="vortex",paused);
  const ripple=mode==="ripple";
  return (
    <svg ref={ref} className={"mark mark-"+mode} viewBox="16 16 208 208" fill="none" aria-hidden="true">
      <g stroke="currentColor" strokeWidth="3.2" strokeLinecap="round">
        {BASE_CIRCLES.map(c=>(
          <ellipse key={c.index} cx={c.cx} cy={c.cy} rx={CIRCLE_RADIUS} ry={CIRCLE_RADIUS}
            style={ripple ? {
              "--dx":c.cos*5.5+"px", "--dy":c.sin*5.5+"px",
              animationDelay: -c.index/CIRCLE_COUNT*3.2+"s"
            } : {"--length": CIRCUMFERENCE,animationDelay:c.index*.045+"s"}}
          />
        ))}
      </g>
    </svg>
  );
});
