# AstrBot 获取特定表情包插件

这是一个为 AstrBot 设计的高度可配置、可扩展的获取特定表情包的llm工具插件。

它允许你通过简单的配置，添加来自**网络 API**或**本地文件夹**的多种表情包，并通过 LLM 智能调用。

## ✨ 核心特点

* **LLM 智能调用**: 用户可以通过自然语言（如 "给我5张doro表情包"）获取表情包。
* **高度可配置**: 只需修改 `main.py` 中的 `STICKER_CONFIG` 字典，即可轻松添加或删除表情包类型。
* **网络 + 本地支持**:
    * **网络 (Network)**: 可对接任何返回随机图片 URL 的 API (如 Doro, 柴郡猫)。
    * **本地 (Local)**: 可直接读取你放在插件数据文件夹中的本地图片。
* **网络缓存**: 从网络 API 获取的图片会自动缓存在本地。
* **失败回退**: 当网络 API 请求失败或超时时，插件会自动从该类型的**本地缓存**中随机发送一张，极大提升了插件的健壮性。
* **智能重试**: 插件会主动重试失败的 API 请求，以保证尽可能满足用户请求的数量。
* **合并转发**: 当用户请求多张图片时（最多10张），插件会自动将所有图片放入一个合并转发消息中发送。

## 🚀 如何使用

通过 LLM 对话，向机器人发送指令即可。

**示例:**
* "给我来5张doro表情包"
* "来一张柴郡猫表情包"
* "给我几张 memes" (如果你配置了本地的 "memes" 类型)

## ⚙️ 如何配置 (重要!)

配置是本插件的核心。你需要**编辑 `main.py` 文件**顶部的 `STICKER_CONFIG` 字典。

```python
# [!!!] 核心配置字典
# 在这里添加或修改你的表情包
# 键名 (如 "doro", "memes") 将用于 LLMTool 的 category 参数
STICKER_CONFIG: Dict[str, StickerConfig] = {
    # ... (配置详情见 main.py) ...
}
```

### 1.添加网络表情包 (带缓存)
你需要提供一个 `api_url` 和一个 `cache_dir` (缓存子目录名)。
```json
"doro": {
        "type": "network",
        "api_url": "https://www.doro.asia/api/random-sticker",
        "cache_dir": "doro_cache",
    },
    "cheshire": {
        "type": "network",
        "api_url": "https://www.cheshire.asia/api/random-sticker",
        "cache_dir": "cheshire_cache",
    },
    "柴郡猫": { # 你可以添加中文别名，指向同一个配置
        "type": "network",
        "api_url": "https://www.cheshire.asia/api/random-sticker",
        "cache_dir": "cheshire_cache",
    },
```

### 2.添加本地表情包
你需要提供一个 `local_dir` (本地表情包的子目录名)。  
```python
"memes": { 
        "type": "local",
        "local_dir": "local_memes", 
    }
```

> **放置本地表情包文件**
> 1. 找到你的AstrBot数据目录下的 `astrbot_plugin_random_emoji_images` 文件夹 (插件会自动创建)。
> 2. 在该目录下，创建你在 `local_dir` 中配置的文件夹名（例如 `local_memes`）。
> 3. 将你的 .jpg, .jpeg, .png, .gif 表情包文件放入该文件夹。
> 4. 示例路径: `.../data/plugin_data/astrbot_plugin_random_emoji_images/local_memes/meme1.jpg`

### 3.更新 LLM Tool 描述
最后，你必须更新 `@filter.llm_tool` 的 `Args` 注释，告诉 LLM 你新增了哪些类型。
找到 `get_random_stickers` 函数，修改 `category(string)` 的描述：
```python
@filter.llm_tool(name="get_random_stickers")
    async def get_random_stickers(self, event: AstrMessageEvent, category: str, num_images: int = 1) -> MessageEventResult:
        '''获取随机表情包。
        Args:
            # [!!!] 在这里修改你支持的类型
            category(string): 想要的表情包类型。必须是 "doro", "柴郡猫" 或 "memes" 之一。
            num_images(number): 想要的表情包数量。如果用户没说具体数量(如"doro表情包")，默认为1。如果用户说"几张"，请传入 3。
        '''
```