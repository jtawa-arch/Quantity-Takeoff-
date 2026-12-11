/* Marker visibility policy; shared by the viewer and Node regression tests. */
(function(root){
 'use strict';
 function plan(marks,selected,view,width,height,margin,limit=1500){
  const inView=marks.filter(m=>{
   const x=m.x*width,y=m.y*height;
   return x>=view.x-margin&&x<=view.x+view.w+margin&&y>=view.y-margin&&y<=view.y+view.h+margin;
  });
  const priority=inView.filter(m=>m.status==='pending'||selected.has(m.id));
  const ordinary=inView.filter(m=>m.status!=='pending'&&!selected.has(m.id));
  const remaining=ordinary.slice(0,Math.max(0,limit-priority.length));
  // Pending and selected markers are never dropped by the density limit.
  // Paint them last so confirmed markers cannot cover a pending border.
  const pending=priority.filter(m=>!selected.has(m.id));
  const chosen=priority.filter(m=>selected.has(m.id));
  return {rows:[...remaining,...pending,...chosen],total:inView.length,
          pending:inView.filter(m=>m.status==='pending').length,
          omitted:ordinary.length-remaining.length};
 }
 if(typeof module==='object'&&module.exports)module.exports={plan};
 else root.BauenMarkers={plan};
})(globalThis);
