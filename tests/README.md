# 回归测试导航

在仓库根目录执行（Linux / CI 需加 `QT_QPA_PLATFORM=offscreen`）：

```bash
PYTHONPATH=src QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```

| 测试文件 | 验证内容 |
| --- | --- |
| [test_release.py](test_release.py) | 便携版打包、Inno Setup UTF-8 BOM、CLI 分发、双命名 Hook/自更新兼容、零 Pillow 绿幕切图器、主题与应用内关于声明 |
| [test_quota.py](test_quota.py) | Claude 凭据读取顺序、401 重读、429 退避、命令行兜底解析与缓存过期 |
| [test_codex.py](test_codex.py) / [test_codex_rpc.py](test_codex_rpc.py) / [test_codex_stats.py](test_codex_stats.py) | Codex 会话解析、只读额度 RPC 与历史统计去重 |
| [test_antigravity.py](test_antigravity.py) | Antigravity / Gemini 本机 RPC 探测与配额解析 |
| [test_providers.py](test_providers.py) / [test_providers_ux.py](test_providers_ux.py) | 多平台插件接口、DeepSeek、Copilot、自定义 API 预设与密钥存储 |
| [test_strip.py](test_strip.py) / [test_unified_glass_dock.py](test_unified_glass_dock.py) | 顶部额度条、边缘竖条、重置倒计时/时刻、拖拽排序与磨砂玻璃透明度 |
| [test_stats.py](test_stats.py) / [test_agent_codex.py](test_agent_codex.py) / [test_sync.py](test_sync.py) | 统一统计大盘、跨平台扫描器与多设备加密同步去重 |
| [test_live.py](test_live.py) / [test_usage.py](test_usage.py) | 实时上下文占用、缓存倒计时、耗尽预测与价格表 |
| [test_v060.py](test_v060.py) / [test_v080_features.py](test_v080_features.py) / [test_v085_milestone.py](test_v085_milestone.py) | 新手引导、PNG 分享卡、`.petpkg` 皮肤包、台词包与自适应帧率 |
| [test_v095_features.py](test_v095_features.py) / [test_v097_settings_ux.py](test_v097_settings_ux.py) / [test_v099_milestone.py](test_v099_milestone.py) | 审批卡防卡死、Webhook 推送、自定义强调色、滚轮防误触、单实例唤醒与休眠恢复刷新 |
| [test_v100_bugfixes.py](test_v100_bugfixes.py) | 卡拖拽（悬停躲鼠标）修复、顶部条与面板防卡拖拽、穿透模式隐藏 HUD 与双击动作保护 |
| [test_sprite_slicer_holes.py](test_sprite_slicer_holes.py) | 绿幕切图器抠掉被角色围住的封闭底色（马尾、手臂缝），同时保留角色本身的深绿配色与细小细节，品红底同样适用 |
| [test_v110_pure_pet_wellness.py](test_v110_pure_pet_wellness.py) | 纯桌宠模式开关、久坐站立倒计时、喝水打卡、20-20-20 护眼、快捷闹钟、下班倒计时、待办、亲密度与日常面板/微胶囊/提醒卡 |

全部测试使用临时目录与本地模拟替身，不会向任何外部 AI 平台发起真实请求。
