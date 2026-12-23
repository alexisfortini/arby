// A swipe only exposes shortcuts. All actions also have a non-gesture path.
(() => {
  'use strict';
  const {icon,esc} = window.RB;
  const rows = new WeakMap();
  let active, drag, suppress;
  function reveal(group) {
    if (active && active !== group) close();
    active = group;
    const row = rows.get(group);
    if (!row.tray) {
      const tray = document.createElement('div');
      tray.className = 'row-tray';
      tray.inert = true;
      for (const action of row.actions) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = action.danger ? 'destructive' : '';
        button.innerHTML = icon(action.icon) + '<span>' + esc(action.label) + '</span>';
        button.onclick = event => {
          event.stopPropagation();
          close(true);
          action.run(button);
        };
        tray.append(button);
      }
      group.append(tray);
      row.tray = tray;
    }
    return row;
  }
  function open(group, focus=false) {
    const row = reveal(group);
    group.classList.remove('dragging');
    group.classList.add('revealed');
    group.style.setProperty('--offset', -row.tray.offsetWidth + 'px');
    row.tray.inert = false;
    row.trigger?.setAttribute('aria-expanded','true');
    if (focus) row.tray.firstElementChild.focus({preventScroll:true});
  }
  function close(restore=false) {
    if (!active) return;
    const {tray,trigger,content} = rows.get(active);
    active.classList.remove('dragging','revealed');
    active.style.removeProperty('--offset');
    trigger?.setAttribute('aria-expanded','false');
    if (restore && tray.contains(document.activeElement)) {
      (trigger || content.querySelector('button:not(:disabled),a,input'))?.focus({preventScroll:true});
    }
    tray.inert = true;
    active = null;
  }
  function cancel() {
    if (drag?.moving) close();
    drag = null;
  }
  // Keep vertical pan, pinch zoom and both screen edges with the system.
  document.addEventListener('pointerdown',event=>{
    suppress = null;
    if (drag || !event.isPrimary) return cancel();
    const group = event.target.closest('.row-actions');
    if (group !== active) close();
    // Mouse focus and taps on form controls can move before pointerup.
    if (active && !event.target.closest('.row-tray') && !rows.get(active).trigger?.contains(event.target)) {
      suppress = group;
      if (event.pointerType==='mouse' || event.target.closest('input,select,textarea')) {
        close();
        return;
      }
    }
    if (!rows.has(group) || event.pointerType==='mouse' || event.clientX<28 ||
        event.clientX>innerWidth-28 || event.target.closest('.row-tray,input,select,textarea,:disabled') ||
        rows.get(group).disabled()) return;
    drag = {group, id:event.pointerId, x:event.clientX, y:event.clientY, wasOpen:group===active};
  },{passive:true});
  document.addEventListener('pointermove',event=>{
    if (!drag || drag.id!==event.pointerId) return;
    const dx = event.clientX-drag.x, dy = event.clientY-drag.y;
    const {group,wasOpen} = drag;
    if (!drag.moving) {
      if (Math.max(Math.abs(dx),Math.abs(dy))<9) return;
      if ((!wasOpen && dx>0) || Math.abs(dx)<1.5*Math.abs(dy)) return cancel();
      if (!group.isConnected) return cancel();
      if (event.isTrusted) group.setPointerCapture(event.pointerId);
      drag.moving = true;
      drag.width = reveal(group).tray.offsetWidth;
      group.classList.add('dragging');
    }
    const offset = Math.max(-drag.width, Math.min(0,dx - (wasOpen ? drag.width : 0)));
    group.style.setProperty('--offset',offset+'px');
  },{passive:true});
  document.addEventListener('pointerup',event=>{
    if (!drag || drag.id!==event.pointerId) return;
    const {moving,group,wasOpen,x,width} = drag;
    drag = null;
    // A tap on the revealed row dismisses it. Focus may shift before click.
    if (!moving) {
      if (wasOpen) { suppress=group; close(); }
      return;
    }
    suppress = event.isTrusted ? group : null;
    const distance = x-event.clientX;
    if (wasOpen ? distance>-32 : distance>=Math.min(width*.45,56)) open(group);
    else close();
  });
  document.addEventListener('pointercancel',cancel);
  document.addEventListener('click',event=>{
    const group = event.target.closest('.row-actions');
    if (group && group===suppress && event.detail && !event.target.closest('.row-tray')) {
      suppress = null;
    } else if (active && active===group && !event.target.closest('.row-tray') &&
               !rows.get(group).trigger?.contains(event.target)) {
      close();
      if (!event.detail) return;
    } else return;
    event.preventDefault();
    event.stopImmediatePropagation();
  },true);
  document.addEventListener('keydown',event=>{
    if (!active || event.key!=='Escape') return;
    event.preventDefault();
    event.stopPropagation();
    close(true);
  },true);
  document.addEventListener('focusin',event=>{
    // WebKit focuses the nearest focusable container between pointerdown and click.
    if (!active || event.target.contains(active)) return;
    const {tray,trigger}=rows.get(active);
    if (!tray.contains(event.target) && !trigger?.contains(event.target)) close();
  });
  document.addEventListener('scroll',()=>{if (!drag) close();},{capture:true,passive:true});
  document.addEventListener('close',()=>close(),true);
  window.addEventListener('resize',()=>{cancel();close();});
  window.RB.rowActions = (content,actions,trigger=null,disabled=()=>false) => {
    const group = document.createElement('div');
    group.className = 'row-actions';
    if (content.parentNode) content.replaceWith(group);
    group.append(content);
    rows.set(group,{content,actions,trigger,disabled});
    if (trigger) {
      trigger.setAttribute('aria-expanded','false');
      trigger.addEventListener('click',event=>{
        event.stopPropagation();
        if (active===group) close();
        else open(group,true);
      });
    }
    return group;
  };
})();
