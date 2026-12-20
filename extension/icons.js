"use strict";
const icon=(()=>{
  const paths={
    board:"M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2Z M7 7h3v3H7z M14 14h3v3h-3z M7 16h3v-2 M17 8h-3v2",
    layers:"m12 3 10 5-10 5L2 8z M2 12l10 5 10-5 M2 16l10 5 10-5",
    locate:"M12 2v5m0 10v5M2 12h5m10 0h5 M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0 M13 12a1 1 0 1 1-2 0 1 1 0 1 1 2 0",
    refresh:"M20 5v5h-5 M4 19v-5h5 M20 10a8.3 8.3 0 0 0-15-3 M4 14a8.3 8.3 0 0 0 15 3",
    cable:"M5 3v3m5-3v3 M3 6h9v2a4.5 4.5 0 1 1-9 0z M7.5 13v2a4.5 4.5 0 0 0 9 0v-3 M13 12V9h7v3z M15 9V5h3v4",
    moon:"M20 14a8.5 8.5 0 0 1-10-10 8.7 8.7 0 1 0 10 10Z",
    sun:"M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0 M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1",
    down:"m6 9 6 6 6-6",next:"m9 6 6 6-6 6",back:"M20 12H4 M11 5l-7 7 7 7",
    close:"M6 6l12 12M6 18 18 6",undo:"M10 5 4 11l6 6 M5 11h10q5 0 5 6v2",
    search:"M16 10a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0 M15 15l6 6",
    export:"M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4",
    file:"M5 3h9l5 5v13H5Z M13 3v6h6M9 13h6m-6 4h4",
    upload:"M12 15V3m-5 5 5-5 5 5 M4 15v4q0 2 2 2h12q2 0 2-2v-4",
    check:"M4 13l5 5L20 6",warn:"M12 3L2 20h20Z M12 9v4 m0 3v.4",
    arrow:"M3 12h18 M15 6l6 6-6 6",
    swap:"M4 8h16l-4-4M20 16H4l4 4",
    edit:"M4 16 16 4l4 4L8 20H4Z M13 7l4 4"
  };
  return name=>`<svg aria-hidden="true" focusable="false" viewBox="0 0 24 24"><path d="${paths[name]}"/></svg>`;
})();
