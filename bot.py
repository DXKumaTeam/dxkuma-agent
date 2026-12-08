"""本地/真机启动入口：注册 OneBot 11 适配器并装载本插件。"""

import nonebot
from nonebot.adapters.onebot.v11 import Adapter as OneBot11Adapter

nonebot.init()
driver = nonebot.get_driver()
driver.register_adapter(OneBot11Adapter)

nonebot.load_plugin("dxkuma_agent.entry_reactive")

if __name__ == "__main__":
    nonebot.run()
