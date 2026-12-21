// 与官方 SDK 的 IIFE 导出名一致，仅在用户点击菜单时加载面板。
var edaEsbuildExportName = (() => {
  function activate() {}
  async function openAssistant() {
    try {
      const id="robopower";
      if(await eda.sys_IFrame.showIFrame(id)) return true;
      const shown=await eda.sys_IFrame.openIFrame("/iframe/index.html",460,608,id,{
        title:"RoboPower · 分电板助手 0.2.2",minimizeButton:true,maximizeButton:true,grayscaleMask:false
      });
      if(shown) return true;
    } catch (error) {
      eda.sys_Message.showToastMessage("RoboPower 打开失败 · "+String(error.message||error));
      return false;
    }
    eda.sys_Message.showToastMessage("无法显示分电板助手，请检查扩展是否已启用");
    return false;
  }
  return {activate,openAssistant};
})();
