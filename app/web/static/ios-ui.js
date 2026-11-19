/* Arby iOS Native UI Engine: SF Symbols, Large Title Collapse, Sheet Gestures & Haptics */
(() => {
  'use strict';

  const SF_OUTLINE = {
    'activity': '<polyline points="22 12 18 12 15 20 9 4 6 12 2 12"/>',
    'alert-circle': '<circle cx="12" cy="12" r="9.5"/><line x1="12" y1="7.5" x2="12" y2="12.5"/><circle cx="12" cy="16" r="1" fill="currentColor" stroke="none"/>',
    'alert-triangle': '<path d="M10.3 3.9 2.2 18a2 2 0 0 0 1.7 3h16.2a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/><line x1="12" y1="9.5" x2="12" y2="13.5"/><circle cx="12" cy="17" r="1" fill="currentColor" stroke="none"/>',
    'arrow-left': '<line x1="19" y1="12" x2="5" y2="12"/><polyline points="11.5 5.5 5 12 11.5 18.5"/>',
    'arrow-left-right': '<polyline points="17 3 21 7 17 11"/><line x1="3" y1="7" x2="21" y2="7"/><polyline points="7 21 3 17 7 13"/><line x1="21" y1="17" x2="3" y2="17"/>',
    'arrow-right': '<line x1="5" y1="12" x2="19" y2="12"/><polyline points="12.5 5.5 19 12 12.5 18.5"/>',
    'arrow-up': '<line x1="12" y1="19" x2="12" y2="5"/><polyline points="5.5 11.5 12 5 18.5 11.5"/>',
    'arrow-up-right': '<line x1="7" y1="17" x2="17" y2="7"/><polyline points="8 7 17 7 17 16"/>',
    'book-open': '<path d="M2 5.5A2.5 2.5 0 0 1 4.5 3H10a2 2 0 0 1 2 2v14.5a1.5 1.5 0 0 0-1.5-1.5H4.5A2.5 2.5 0 0 1 2 15.5Z"/><path d="M22 5.5A2.5 2.5 0 0 0 19.5 3H14a2 2 0 0 0-2 2v14.5a1.5 1.5 0 0 1 1.5-1.5h6A2.5 2.5 0 0 0 22 15.5Z"/>',
    'bookmark-plus': '<path d="M19 21l-7-4.5L5 21V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2Z"/><line x1="12" y1="7.5" x2="12" y2="13.5"/><line x1="9" y1="10.5" x2="15" y2="10.5"/>',
    'brain': '<path d="M9.5 4a3.5 3.5 0 0 0-3.4 4.3A3.5 3.5 0 0 0 4.5 14a3.5 3.5 0 0 0 2.6 5.5A3.5 3.5 0 0 0 12 19V5a3.5 3.5 0 0 0-2.5-1Z"/><path d="M14.5 4a3.5 3.5 0 0 1 3.4 4.3A3.5 3.5 0 0 1 19.5 14a3.5 3.5 0 0 1-2.6 5.5A3.5 3.5 0 0 1 12 19V5a3.5 3.5 0 0 1 2.5-1Z"/>',
    'bug': '<rect x="7.5" y="7" width="9" height="12" rx="4.5"/><path d="M9 7V5a3 3 0 0 1 6 0v2"/><path d="M4 11h3.5M16.5 11H20M4.5 16h3M16.5 16h3M5 7l2.5 2M19 7l-2.5 2"/>',
    'calendar': '<rect x="3" y="4.5" width="18" height="16.5" rx="3"/><line x1="3" y1="9.5" x2="21" y2="9.5"/><line x1="8" y1="2.5" x2="8" y2="6"/><line x1="16" y1="2.5" x2="16" y2="6"/>',
    'calendar-days': '<rect x="3" y="4.5" width="18" height="16.5" rx="3"/><line x1="3" y1="9.5" x2="21" y2="9.5"/><line x1="8" y1="2.5" x2="8" y2="6"/><line x1="16" y1="2.5" x2="16" y2="6"/><circle cx="8" cy="13.5" r="1" fill="currentColor" stroke="none"/><circle cx="12" cy="13.5" r="1" fill="currentColor" stroke="none"/><circle cx="16" cy="13.5" r="1" fill="currentColor" stroke="none"/><circle cx="8" cy="17" r="1" fill="currentColor" stroke="none"/><circle cx="12" cy="17" r="1" fill="currentColor" stroke="none"/>',
    'camera': '<path d="M4 8a2.5 2.5 0 0 1 2.5-2.5h1.8l1.2-2h5l1.2 2h1.8A2.5 2.5 0 0 1 20 8v9.5a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 17.5Z"/><circle cx="12" cy="12.8" r="3.4"/>',
    'carrot': '<path d="M7.8 20.2c-1.1 1.1-2.7 1.2-3.4.5s-.6-2.3.5-3.4c2.4-2.4 7.7-9.6 10.6-6.7 2.9 2.9-4.3 8.2-7.7 9.6Z"/><path d="M15.5 8.5c0-2.5 1.5-4.5 3.5-5M15.5 8.5c2.5 0 4.5-1.5 5-3.5M15.5 8.5l2.5-2.5"/>',
    'check': '<polyline points="4.5 12.5 9.5 17.5 19.5 6.5"/>',
    'check-check': '<polyline points="2.5 12.5 7 17 15.5 7"/><polyline points="9.5 12.5 14 17 21.5 7"/>',
    'check-circle': '<circle cx="12" cy="12" r="9.5"/><polyline points="8 12.3 10.8 15 16.3 9.2"/>',
    'check-circle-2': '<circle cx="12" cy="12" r="9.5"/><polyline points="8 12.3 10.8 15 16.3 9.2"/>',
    'check-square': '<rect x="3.5" y="3.5" width="17" height="17" rx="4"/><polyline points="8 12.3 10.8 15 16.3 9.2"/>',
    'chef-hat': '<path d="M6.5 15.5a4 4 0 0 1-.8-7.9A4.8 4.8 0 0 1 15 6.1a4 4 0 0 1 2.5 9.4V19a1.5 1.5 0 0 1-1.5 1.5H8A1.5 1.5 0 0 1 6.5 19Z"/><line x1="6.5" y1="16.5" x2="17.5" y2="16.5"/>',
    'chevron-down': '<polyline points="6 9 12 15 18 9"/>',
    'chevron-left': '<polyline points="15 5 8 12 15 19"/>',
    'chevron-right': '<polyline points="9 5 16 12 9 19"/>',
    'chevron-up': '<polyline points="6 15 12 9 18 15"/>',
    'clock': '<circle cx="12" cy="12" r="9.5"/><polyline points="12 6.8 12 12 15.5 14"/>',
    'clock-3': '<circle cx="12" cy="12" r="9.5"/><polyline points="12 6.8 12 12 16.5 12"/>',
    'coffee': '<path d="M4 8h12v7a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5Z"/><path d="M16 9.5h2a2.5 2.5 0 0 1 0 5h-2"/><line x1="7" y1="3.5" x2="7" y2="5.5"/><line x1="12" y1="3.5" x2="12" y2="5.5"/>',
    'ellipsis': '<circle cx="5.5" cy="12" r="1.5" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.5" fill="currentColor" stroke="none"/><circle cx="18.5" cy="12" r="1.5" fill="currentColor" stroke="none"/>',
    'external-link': '<path d="M14 4h6v6"/><line x1="10" y1="14" x2="20" y2="4"/><path d="M19 13.5v4.5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h4.5"/>',
    'eye': '<path d="M2.2 12s3.5-6.5 9.8-6.5 9.8 6.5 9.8 6.5-3.5 6.5-9.8 6.5S2.2 12 2.2 12Z"/><circle cx="12" cy="12" r="2.8"/>',
    'eye-off': '<path d="M3 3l18 18"/><path d="M10.6 5.7A9.8 9.8 0 0 1 12 5.5c6.3 0 9.8 6.5 9.8 6.5a16.8 16.8 0 0 1-3.3 4.2"/><path d="M6.4 6.6A17 17 0 0 0 2.2 12s3.5 6.5 9.8 6.5a9.7 9.7 0 0 0 4.5-1"/>',
    'file-text': '<path d="M6 3h8l4 4v13a1.5 1.5 0 0 1-1.5 1.5h-10A1.5 1.5 0 0 1 5 20V4.5A1.5 1.5 0 0 1 6.5 3Z"/><polyline points="14 3 14 7.5 18.5 7.5"/><line x1="8.5" y1="12" x2="15.5" y2="12"/><line x1="8.5" y1="16" x2="13.5" y2="16"/>',
    'flame': '<path d="M12 2.8c.5 3.6 5 5.4 5 10.2a5 5 0 1 1-10 0c0-2.5 1.4-4.7 2.8-6.1.2 1.7 1 2.7 1.7 3 .2-2.2.1-4.8.5-7.1Z"/>',
    'folder': '<path d="M3.5 6.5A2 2 0 0 1 5.5 4.5h4l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2Z"/>',
    'house': '<path d="M3 10.8 12 3.5l9 7.3"/><path d="M5.5 9.2V19.5A1.5 1.5 0 0 0 7 21h3.5v-5.5a1.5 1.5 0 0 1 3 0V21H17a1.5 1.5 0 0 0 1.5-1.5V9.2"/>',
    'info': '<circle cx="12" cy="12" r="9.5"/><line x1="12" y1="11" x2="12" y2="16.5"/><circle cx="12" cy="7.8" r="1" fill="currentColor" stroke="none"/>',
    'key': '<circle cx="8" cy="15" r="4"/><path d="M11 12.2 19.5 4l1.5 1.5M16.5 7l2 2"/>',
    'layers': '<polygon points="12 3 3 8 12 13 21 8 12 3"/><polyline points="3 12.5 12 17.5 21 12.5"/><polyline points="3 17 12 22 21 17"/>',
    'layers-2': '<polygon points="12 3 3 8.5 12 14 21 8.5 12 3"/><polyline points="3 14.5 12 20 21 14.5"/>',
    'lightbulb': '<path d="M8.5 14.8C7.2 13.7 6.5 12 6.5 10a5.5 5.5 0 1 1 11 0c0 2-.7 3.7-2 4.8-.6.5-1 1.2-1 2v.4h-5v-.4c0-.8-.4-1.5-1-2Z"/><line x1="9.5" y1="20.5" x2="14.5" y2="20.5"/>',
    'list': '<line x1="8" y1="6.5" x2="20" y2="6.5"/><line x1="8" y1="12" x2="20" y2="12"/><line x1="8" y1="17.5" x2="20" y2="17.5"/><circle cx="4.2" cy="6.5" r="1" fill="currentColor" stroke="none"/><circle cx="4.2" cy="12" r="1" fill="currentColor" stroke="none"/><circle cx="4.2" cy="17.5" r="1" fill="currentColor" stroke="none"/>',
    'list-ordered': '<line x1="10" y1="6.5" x2="20" y2="6.5"/><line x1="10" y1="12" x2="20" y2="12"/><line x1="10" y1="17.5" x2="20" y2="17.5"/><path d="M4 5.5h1.5v3.5M4 11.2a1.2 1.2 0 0 1 2 .9c0 .9-2 1.8-2 2.4h2.2M4 17h1.5a1 1 0 0 1 0 2H4"/>',
    'loader-2': '<path d="M12 3a9 9 0 1 1-8.5 6"/>',
    'lock': '<rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
    'mail': '<rect x="3" y="5" width="18" height="14" rx="2.5"/><polyline points="3.5 6.5 12 13 20.5 6.5"/>',
    'maximize-2': '<polyline points="15 4 20 4 20 9"/><line x1="14" y1="10" x2="20" y2="4"/><polyline points="9 20 4 20 4 15"/><line x1="10" y1="14" x2="4" y2="20"/>',
    'messages-square': '<path d="M14 9a2 2 0 0 1-2 2H6.5L3 14.5V5a2 2 0 0 1 2-2h7a2 2 0 0 1 2 2Z"/><path d="M18 9h1a2 2 0 0 1 2 2v9.5L17.5 17H11a2 2 0 0 1-2-2v-1"/>',
    'minimize-2': '<polyline points="4 14 10 14 10 20"/><line x1="3" y1="21" x2="10" y2="14"/><polyline points="20 10 14 10 14 4"/><line x1="21" y1="3" x2="14" y2="10"/>',
    'minus': '<line x1="5" y1="12" x2="19" y2="12"/>',
    'moon': '<path d="M20 14.5A8.2 8.2 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5Z"/>',
    'notebook-pen': '<rect x="4" y="3.5" width="13" height="17" rx="2"/><line x1="8" y1="3.5" x2="8" y2="20.5"/><path d="m14.5 15.5 5.2-5.2a1.4 1.4 0 0 1 2 2l-5.2 5.2L14 18Z"/>',
    'package-open': '<path d="M3.5 8.5 12 4l8.5 4.5v7L12 20l-8.5-4.5Z"/><polyline points="3.5 8.5 12 13 20.5 8.5"/><line x1="12" y1="13" x2="12" y2="20"/>',
    'pen-tool': '<path d="m15.5 5 3.5 3.5-8.5 8.5-4.5 1 1-4.5Z"/><line x1="13.5" y1="7" x2="17" y2="10.5"/>',
    'pencil': '<path d="m16.5 4.5 3 3L8 19l-4 1 1-4Z"/>',
    'plus': '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
    'plus-circle': '<circle cx="12" cy="12" r="9.5"/><line x1="12" y1="8" x2="12" y2="16"/><line x1="8" y1="12" x2="16" y2="12"/>',
    'refresh-cw': '<path d="M20 11a8 8 0 0 0-14.6-4.5L3.5 8.5"/><polyline points="3.5 4 3.5 8.5 8 8.5"/><path d="M4 13a8 8 0 0 0 14.6 4.5l1.9-2"/><polyline points="20.5 20 20.5 15.5 16 15.5"/>',
    'search': '<circle cx="10.5" cy="10.5" r="6.8"/><line x1="15.5" y1="15.5" x2="20.5" y2="20.5"/>',
    'settings-2': '<circle cx="12" cy="12" r="3.2"/><path d="M12 2.8v2M12 19.2v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2.8 12h2M19.2 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/><circle cx="12" cy="12" r="7.2" stroke-dasharray="3.2 2.4"/>',
    'shield-check': '<path d="M12 3 4.5 6.2v5.6c0 4.6 3.2 8.2 7.5 9.5 4.3-1.3 7.5-4.9 7.5-9.5V6.2Z"/><polyline points="8.8 12.2 11 14.4 15.5 9.8"/>',
    'shopping-basket': '<path d="M5 10.5h14l-1.5 8a2 2 0 0 1-2 1.6h-7a2 2 0 0 1-2-1.6Z"/><path d="M8.5 10.5 11 5.2M15.5 10.5 13 5.2"/><line x1="3" y1="10.5" x2="21" y2="10.5"/>',
    'shopping-cart': '<circle cx="9.2" cy="19.2" r="1.4" fill="currentColor" stroke="none"/><circle cx="17.2" cy="19.2" r="1.4" fill="currentColor" stroke="none"/><path d="M2.5 4.5h3l2.2 10.5h10.5l2-7.5H6.3"/>',
    'sliders': '<line x1="4" y1="6.5" x2="20" y2="6.5"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="17.5" x2="20" y2="17.5"/><circle cx="8.5" cy="6.5" r="2" fill="rgb(var(--surface))"/><circle cx="15.5" cy="12" r="2" fill="rgb(var(--surface))"/><circle cx="10.5" cy="17.5" r="2" fill="rgb(var(--surface))"/>',
    'sliders-horizontal': '<line x1="4" y1="6.5" x2="20" y2="6.5"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="17.5" x2="20" y2="17.5"/><circle cx="8.5" cy="6.5" r="2" fill="rgb(var(--surface))"/><circle cx="15.5" cy="12" r="2" fill="rgb(var(--surface))"/><circle cx="10.5" cy="17.5" r="2" fill="rgb(var(--surface))"/>',
    'sparkles': '<path d="M12 3.2 13.7 8.3 18.8 10 13.7 11.7 12 16.8 10.3 11.7 5.2 10 10.3 8.3Z"/><path d="M18.5 15l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8Z"/>',
    'square': '<rect x="5.5" y="5.5" width="13" height="13" rx="2.5"/>',
    'star': '<polygon points="12 3.5 14.7 8.9 20.6 9.8 16.3 13.9 17.3 19.8 12 17 6.7 19.8 7.7 13.9 3.4 9.8 9.3 8.9"/>',
    'sun': '<circle cx="12" cy="12" r="4.2"/><line x1="12" y1="2.5" x2="12" y2="5"/><line x1="12" y1="19" x2="12" y2="21.5"/><line x1="4.9" y1="4.9" x2="6.7" y2="6.7"/><line x1="17.3" y1="17.3" x2="19.1" y2="19.1"/><line x1="2.5" y1="12" x2="5" y2="12"/><line x1="19" y1="12" x2="21.5" y2="12"/><line x1="4.9" y1="19.1" x2="6.7" y2="17.3"/><line x1="17.3" y1="6.7" x2="19.1" y2="4.9"/>',
    'terminal': '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><polyline points="7.5 9.5 10.5 12 7.5 14.5"/><line x1="12.5" y1="14.5" x2="16.5" y2="14.5"/>',
    'trash-2': '<path d="M4.5 6.5h15"/><path d="M9 6.5V4.5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/><path d="M6.5 6.5 7.5 19a1.8 1.8 0 0 0 1.8 1.6h5.4a1.8 1.8 0 0 0 1.8-1.6l1-12.5"/><line x1="10" y1="10.5" x2="10" y2="16.5"/><line x1="14" y1="10.5" x2="14" y2="16.5"/>',
    'user': '<circle cx="12" cy="8" r="3.8"/><path d="M5 20a7 7 0 0 1 14 0"/>',
    'users': '<circle cx="9.2" cy="8.2" r="3.4"/><path d="M3 19.5a6.2 6.2 0 0 1 12.4 0"/><circle cx="16.8" cy="9" r="2.6"/><path d="M16.5 14a5 5 0 0 1 4.5 5.2"/>',
    'utensils': '<path d="M6.5 3.5v6a2.5 2.5 0 0 0 5 0v-6"/><line x1="9" y1="3.5" x2="9" y2="20.5"/><path d="M16.5 3.5c1.8 0 2.8 2 2.8 5 0 2-1 3.5-2.8 3.5v8.5"/>',
    'wand-2': '<path d="m14.5 4.5 5 5-11 11-5-5Z"/><line x1="12.5" y1="6.5" x2="17.5" y2="11.5"/><path d="M5 4v3M3.5 5.5h3M18.5 16v3M17 17.5h3"/>',
    'x': '<line x1="6" y1="6" x2="18" y2="18"/><line x1="18" y1="6" x2="6" y2="18"/>'
  };

  /* SF Symbols .fill variants for active/selected tabs and state indicators */
  const SF_FILLED = {
    'house': '<path fill="currentColor" stroke="none" d="M11.35 2.75a1 1 0 0 1 1.3 0l8.5 7.25A1 1 0 0 1 20.5 11.75H19v7.75A1.75 1.75 0 0 1 17.25 21.25h-3a.75.75 0 0 1-.75-.75v-4.75a1.5 1.5 0 0 0-3 0v4.75a.75.75 0 0 1-.75.75h-3A1.75 1.75 0 0 1 5 19.5v-7.75H3.5a1 1 0 0 1-.65-1.75l8.5-7.25Z"/>',
    'calendar-days': '<path fill="currentColor" stroke="none" d="M7.75 2.25a.75.75 0 0 1 .75.75v1h7V3a.75.75 0 0 1 1.5 0v1h1.25A2.75 2.75 0 0 1 21 6.75v1.5H3v-1.5A2.75 2.75 0 0 1 5.75 4H7V3a.75.75 0 0 1 .75-.75ZM3 9.75h18v8.5A2.75 2.75 0 0 1 18.25 21H5.75A2.75 2.75 0 0 1 3 18.25v-8.5Zm5 3a1 1 0 1 0 0 2 1 1 0 0 0 0-2Zm4 0a1 1 0 1 0 0 2 1 1 0 0 0 0-2Zm4 0a1 1 0 1 0 0 2 1 1 0 0 0 0-2Zm-8 3.5a1 1 0 1 0 0 2 1 1 0 0 0 0-2Zm4 0a1 1 0 1 0 0 2 1 1 0 0 0 0-2Z"/>',
    'calendar': '<path fill="currentColor" stroke="none" d="M7.75 2.25a.75.75 0 0 1 .75.75v1h7V3a.75.75 0 0 1 1.5 0v1h1.25A2.75 2.75 0 0 1 21 6.75v1.5H3v-1.5A2.75 2.75 0 0 1 5.75 4H7V3a.75.75 0 0 1 .75-.75ZM3 9.75h18v8.5A2.75 2.75 0 0 1 18.25 21H5.75A2.75 2.75 0 0 1 3 18.25v-8.5Z"/>',
    'carrot': '<path fill="currentColor" stroke="none" d="M18.6 3.1a.9.9 0 0 1 .9.9c0 2.3-1.4 4.1-3.3 4.8a5 5 0 0 1 .8 1.5c1.5 2.8-5.1 9.1-8.9 10.6-1.4.6-3 .4-3.9-.5s-1.1-2.5-.5-3.9c1.5-3.8 7.8-10.4 10.6-8.9.5.2.9.5 1.3.9.4-2.8 1.8-5.4 3-5.4Z"/>',
    'book-open': '<path fill="currentColor" stroke="none" d="M2 5.2A2.2 2.2 0 0 1 4.2 3h5.55A2.25 2.25 0 0 1 12 5.25V19.6a.6.6 0 0 1-.96.48A2.8 2.8 0 0 0 9.4 19.5H4.2A2.2 2.2 0 0 1 2 17.3V5.2Zm20 0A2.2 2.2 0 0 0 19.8 3h-5.55A2.25 2.25 0 0 0 12 5.25V19.6a.6.6 0 0 0 .96.48 2.8 2.8 0 0 1 1.64-.58h5.2a2.2 2.2 0 0 0 2.2-2.2V5.2Z"/>',
    'lightbulb': '<path fill="currentColor" stroke="none" d="M12 2.5a6.5 6.5 0 0 0-4.4 11.28c.66.6 1.15 1.4 1.24 2.27l.05.45h6.22l.05-.45c.09-.87.58-1.67 1.24-2.27A6.5 6.5 0 0 0 12 2.5Zm-2.5 16a.75.75 0 0 0 0 1.5h5a.75.75 0 0 0 0-1.5h-5Zm1 2.25a.75.75 0 0 0 0 1.5h3a.75.75 0 0 0 0-1.5h-3Z"/>',
    'flame': '<path fill="currentColor" stroke="none" d="M12.2 2.2c.6 3.7 5.3 5.7 5.3 10.6a5.5 5.5 0 1 1-11 0c0-2.7 1.5-5.1 3.1-6.5.3-.3.8-.1.8.3.1 1.4.7 2.2 1.2 2.4.1-2.2 0-4.6.6-6.8Z"/>',
    'shopping-cart': '<path fill="currentColor" stroke="none" d="M2.5 3.75a.75.75 0 0 0 0 1.5h1.9l2.1 9.8a1.75 1.75 0 0 0 1.71 1.38h9.27a1.75 1.75 0 0 0 1.69-1.29l1.8-6.65a.75.75 0 0 0-.72-.94H6.42l-.55-2.55a1.5 1.5 0 0 0-1.47-1.25H2.5ZM9.25 18.25a1.65 1.65 0 1 0 0 3.3 1.65 1.65 0 0 0 0-3.3Zm8.25 0a1.65 1.65 0 1 0 0 3.3 1.65 1.65 0 0 0 0-3.3Z"/>',
    'messages-square': '<path fill="currentColor" stroke="none" d="M4.5 3A2.5 2.5 0 0 0 2 5.5v9.8a.7.7 0 0 0 1.2.5l3-3H12a2.5 2.5 0 0 0 2.5-2.5V5.5A2.5 2.5 0 0 0 12 3H4.5Zm11.5 5.5v1.8a4 4 0 0 1-4 4H9.2v.7A2.5 2.5 0 0 0 11.7 17.5h5.6l3 3a.7.7 0 0 0 1.2-.5V11A2.5 2.5 0 0 0 19 8.5h-3Z"/>',
    'settings-2': '<path fill="currentColor" stroke="none" d="M10.4 2.4a1.6 1.6 0 0 1 3.2 0l.2 1.2a7 7 0 0 1 1.8.8l1-.7a1.6 1.6 0 0 1 2.2 2.2l-.7 1c.3.6.6 1.2.8 1.8l1.2.2a1.6 1.6 0 0 1 0 3.2l-1.2.2a7 7 0 0 1-.8 1.8l.7 1a1.6 1.6 0 0 1-2.2 2.2l-1-.7a7 7 0 0 1-1.8.8l-.2 1.2a1.6 1.6 0 0 1-3.2 0l-.2-1.2a7 7 0 0 1-1.8-.8l-1 .7a1.6 1.6 0 0 1-2.2-2.2l.7-1a7 7 0 0 1-.8-1.8l-1.2-.2a1.6 1.6 0 0 1 0-3.2l1.2-.2a7 7 0 0 1 .8-1.8l-.7-1A1.6 1.6 0 0 1 7.4 3.7l1 .7c.6-.3 1.2-.6 1.8-.8l.2-1.2ZM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6Z"/>',
    'check-circle': '<path fill="currentColor" stroke="none" d="M12 2.25a9.75 9.75 0 1 0 0 19.5 9.75 9.75 0 0 0 0-19.5Zm4.28 7.53-5.15 5.4a.9.9 0 0 1-1.31.02l-2.4-2.3a.9.9 0 1 1 1.25-1.3l1.74 1.67 4.53-4.76a.9.9 0 0 1 1.34 1.27Z"/>',
    'star': '<polygon fill="currentColor" stroke="none" points="12 2.8 14.9 8.7 21.4 9.6 16.7 14.2 17.8 20.6 12 17.6 6.2 20.6 7.3 14.2 2.6 9.6 9.1 8.7"/>',
    'sparkles': '<path fill="currentColor" stroke="none" d="M12 2.5 14 8.2 19.7 10.2 14 12.2 12 17.9 10 12.2 4.3 10.2 10 8.2Zm6.5 12.3 1 2.7 2.7 1-2.7 1-1 2.7-1-2.7-2.7-1 2.7-1Z"/>'
  };

  function shouldFill(el) {
    if (el.dataset.sfFill === 'true') return true;
    const owner = el.closest('[aria-current="page"], .is-selected, .is-active');
    return Boolean(owner);
  }

  function renderSymbol(node) {
    const name = node.getAttribute('data-lucide');
    if (!name || name.includes('{{')) return;
    const filled = shouldFill(node);
    const body = (filled && SF_FILLED[name]) || SF_OUTLINE[name] || SF_OUTLINE['circle'] || '<circle cx="12" cy="12" r="8"/>';
    if (node.tagName.toLowerCase() === 'svg' && node.dataset.sfRendered === `${name}:${filled}`) {
      return;
    }

    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-width', '2.1');
    svg.setAttribute('stroke-linecap', 'round');
    svg.setAttribute('stroke-linejoin', 'round');
    svg.setAttribute('data-lucide', name);
    svg.setAttribute('data-sf-rendered', `${name}:${filled}`);

    for (const attr of node.attributes) {
      if (['data-lucide', 'data-sf-rendered', 'viewbox', 'fill', 'stroke', 'stroke-width', 'stroke-linecap', 'stroke-linejoin'].includes(attr.name.toLowerCase())) {
        continue;
      }
      svg.setAttribute(attr.name, attr.value);
    }
    if (!svg.hasAttribute('aria-hidden') && !svg.hasAttribute('aria-label')) {
      svg.setAttribute('aria-hidden', 'true');
    }
    svg.innerHTML = body;
    node.replaceWith(svg);
  }

  function renderSFSymbols(root = document) {
    if (!root || typeof root.querySelectorAll !== 'function') return;
    root.querySelectorAll('[data-lucide]').forEach(renderSymbol);
  }

  window.renderLucide = () => renderSFSymbols(document);
  window.lucide = { createIcons: () => renderSFSymbols(document) };

  /* Light tactile haptic helper */
  window.triggerHaptic = (style = 'light') => {
    try {
      if (typeof navigator.vibrate === 'function') {
        navigator.vibrate(style === 'error' ? [18, 35, 18] : 10);
      }
    } catch (_) {
      /* Ignore vibration failures on unsupported platforms */
    }
  };

  /* iOS Large Title collapse + Tab Bar scroll-down minimize */
  function initNavigationScroll() {
    const navbar = document.querySelector('.ios-navbar');
    const navTitle = document.getElementById('iosNavbarTitle');
    const tabBar = document.querySelector('.ios-tab-bar');
    const main = document.getElementById('main-content');
    const largeTitle = main ? main.querySelector('h1') : null;

    if (largeTitle && navTitle) {
      const text = largeTitle.textContent.trim();
      if (text) navTitle.textContent = text;
    }

    if (navbar) {
      if (largeTitle && 'IntersectionObserver' in window) {
        const observer = new IntersectionObserver(
          (entries) => {
            const entry = entries[0];
            navbar.classList.toggle('is-scrolled', !entry.isIntersecting && entry.boundingClientRect.top < 80);
          },
          { rootMargin: '-58px 0px 0px 0px', threshold: 0 }
        );
        observer.observe(largeTitle);
      } else {
        const updateNav = () => navbar.classList.toggle('is-scrolled', window.scrollY > 36);
        updateNav();
        window.addEventListener('scroll', updateNav, { passive: true });
      }
    }

    if (tabBar) {
      let lastY = Math.max(0, window.scrollY);
      window.addEventListener('scroll', () => {
        const maxScroll = Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
        const y = Math.max(0, Math.min(window.scrollY, maxScroll));
        if (Math.abs(y - lastY) < 6) return;
        if (y <= 24) {
          tabBar.classList.remove('is-minimized');
        } else if (y > lastY && y > 72) {
          tabBar.classList.add('is-minimized');
        } else if (y < lastY) {
          tabBar.classList.remove('is-minimized');
        }
        lastY = y;
      }, { passive: true });
    }
  }

  /* Native iOS Sheet grabber drag-to-dismiss & detent toggle */
  function initSheetGestures() {
    document.querySelectorAll('.ios-sheet').forEach((sheet) => {
      if (sheet.dataset.iosSheetBound === 'true') return;
      sheet.dataset.iosSheetBound = 'true';

      const handle = sheet.querySelector('.ios-sheet-grabber') || sheet.querySelector('.ios-sheet-toolbar');
      if (!handle) return;

      let startY = 0;
      let currentDy = 0;
      let dragging = false;

      const closeSheet = () => {
        const closeBtn = sheet.querySelector('[data-sheet-close]');
        if (closeBtn) {
          closeBtn.click();
          return;
        }
        const nativeDialog = sheet.closest('dialog');
        if (nativeDialog && nativeDialog.open) {
          nativeDialog.close();
          return;
        }
        const backdrop = sheet.closest('.ios-sheet-backdrop');
        if (backdrop) backdrop.classList.add('hidden');
      };

      const onStart = (clientY) => {
        startY = clientY;
        currentDy = 0;
        dragging = true;
        sheet.style.transition = 'none';
      };

      const onMove = (clientY) => {
        if (!dragging) return;
        const dy = clientY - startY;
        if (dy > 0) {
          currentDy = dy;
          sheet.style.transform = `translateY(${dy}px)`;
        } else {
          currentDy = Math.max(-24, dy * 0.2);
          sheet.style.transform = `translateY(${currentDy}px)`;
        }
      };

      const onEnd = () => {
        if (!dragging) return;
        dragging = false;
        sheet.style.transition = '';
        if (currentDy > 90) {
          sheet.style.transform = '';
          closeSheet();
        } else if (currentDy < -18) {
          sheet.classList.add('is-expanded');
          sheet.style.transform = '';
        } else {
          sheet.style.transform = '';
        }
        currentDy = 0;
      };

      handle.addEventListener('touchstart', (e) => {
        if (e.touches.length !== 1) return;
        if (e.target.closest('button, a, input, select, textarea')) return;
        onStart(e.touches[0].clientY);
      }, { passive: true });

      handle.addEventListener('touchmove', (e) => {
        if (!dragging || e.touches.length !== 1) return;
        onMove(e.touches[0].clientY);
      }, { passive: true });

      handle.addEventListener('touchend', onEnd);
      handle.addEventListener('touchcancel', onEnd);

      const grabber = sheet.querySelector('.ios-sheet-grabber');
      if (grabber) {
        grabber.addEventListener('click', () => {
          sheet.classList.toggle('is-expanded');
        });
      }
    });
  }

  /* Observe Alpine or dynamic DOM mutations so :data-lucide / injected icons render immediately */
  function initMutationObserver() {
    if (!('MutationObserver' in window) || !document.body) return;
    let scheduled = false;
    const schedule = () => {
      if (scheduled) return;
      scheduled = true;
      requestAnimationFrame(() => {
        scheduled = false;
        renderSFSymbols(document);
        initSheetGestures();
      });
    };
    const observer = new MutationObserver((mutations) => {
      for (const m of mutations) {
        if (m.type === 'attributes' && m.attributeName === 'data-lucide') {
          const target = m.target;
          const name = target.getAttribute('data-lucide');
          const filled = shouldFill(target);
          if (target.dataset.sfRendered !== `${name}:${filled}`) {
            schedule();
            return;
          }
        } else if (m.type === 'childList' && m.addedNodes.length) {
          schedule();
          return;
        }
      }
    });
    observer.observe(document.body, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ['data-lucide', 'aria-current']
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    renderSFSymbols(document);
    initNavigationScroll();
    initSheetGestures();
    initMutationObserver();
  });
})();
