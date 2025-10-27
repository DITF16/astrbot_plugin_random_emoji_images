import aiohttp
import asyncio
import base64
import os
import random
import hashlib
from typing import List, Dict, TypedDict, Literal
from astrbot.api.event import AstrMessageEvent
from astrbot.api.star import Context, Star, register
from astrbot.api.event import filter
from astrbot.api import logger
from astrbot.api.message_components import Node, Image
from astrbot.core.star import StarTools

# 单个 API 请求的超时时间
API_REQUEST_TIMEOUT = 5.0

# 表情包配置类型
class NetworkStickerConfig(TypedDict):
    type: Literal["network"]
    api_url: str
    cache_dir: str  # 缓存目录的子路径


class LocalStickerConfig(TypedDict):
    type: Literal["local"]
    local_dir: str  # 本地目录的子路径


StickerConfig = NetworkStickerConfig | LocalStickerConfig

# [!!!] 核心配置字典
# 在这里添加或修改你的表情包
# 键名 (如 "doro", "memes") 将用于 LLMTool 的 category 参数
STICKER_CONFIG: Dict[str, StickerConfig] = {
    "doro": {
        "type": "network",
        "api_url": "https://www.doro.asia/api/random-sticker",
        "cache_dir": "doro_cache",  # 将保存到 .../data/plugin_data/astrbot_plugin_random_emoji_images/doro_cache/
    },
    "cheshire": {
        "type": "network",
        "api_url": "https://www.cheshire.asia/api/random-sticker",
        "cache_dir": "cheshire_cache",
    },
    "柴郡猫": {  # 添加中文别名
        "type": "network",
        "api_url": "https://www.cheshire.asia/api/random-sticker",
        "cache_dir": "cheshire_cache",
    },
    "memes": {  # [示例] 本地表情包
        "type": "local",
        "local_dir": "local_memes",  # 将从 .../data/plugin_data/astrbot_plugin_random_emoji_images/local_memes/ 读取
    },
    # 你可以在这里添加更多...
    # "waifu": {
    #    "type": "local",
    #    "local_dir": "my_waifus"
    # }
}

VALID_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif"}


@register("random_emoji_images", "StickerPlugin", "一个可扩展的随机表情包插件(含缓存)", "4.0.0")
class RandomEmojiPlugin(Star):
    def __init__(self, context: Context):
        super().__init__(context)
        self.session: aiohttp.ClientSession | None = None
        # 获取插件的数据目录
        self.data_dir = StarTools.get_data_dir("astrbot_plugin_random_emoji_images")
        self.category_cache: Dict[str, List[str]] = {}  # 本地文件路径的内存缓存

    async def initialize(self):
        """初始化 Session 和所有本地/缓存目录"""
        connector = aiohttp.TCPConnector(ssl=False)
        self.session = aiohttp.ClientSession(connector=connector)

        # 遍历配置，创建所有必需的目录
        for category, config in STICKER_CONFIG.items():
            if config["type"] == "network":
                dir_path = os.path.join(self.data_dir, config["cache_dir"])
            else:  # local
                dir_path = os.path.join(self.data_dir, config["local_dir"])

            os.makedirs(dir_path, exist_ok=True)
            logger.info(f"[astrbot_plugin_random_emoji_images] 确保目录存在: {dir_path}")

            # 预热本地文件缓存
            if config["type"] == "local":
                self.warm_up_local_cache(category, dir_path)

        logger.info(f"[astrbot_plugin_random_emoji_images] 插件已加载，数据目录: {self.data_dir}")

    def warm_up_local_cache(self, category: str, dir_path: str):
        """扫描本地目录并缓存文件列表"""
        try:
            file_list = []
            for filename in os.listdir(dir_path):
                ext = os.path.splitext(filename)[1].lower()
                if ext in VALID_IMAGE_EXTENSIONS:
                    file_list.append(os.path.join(dir_path, filename))

            self.category_cache[category] = file_list
            logger.info(f"[astrbot_plugin_random_emoji_images] 缓存了 {category} 的 {len(file_list)} 个本地文件。")
        except Exception as e:
            logger.error(f"[astrbot_plugin_random_emoji_images] 缓存本地文件 {dir_path} 失败: {e}")
            self.category_cache[category] = []

    async def fetch_sticker_url(self, api_url: str) -> str | None:
        """调用 API 获取一个随机表情包的 URL"""
        if not self.session or self.session.closed:
            self.session = aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=False))

        try:
            async with self.session.get(api_url, timeout=API_REQUEST_TIMEOUT) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get("success") and data.get("sticker"):
                        return data["sticker"].get("url")
                else:
                    logger.warning(f"[astrbot_plugin_random_emoji_images] 获取 API {api_url} 失败，状态码: {response.status}")
        except asyncio.TimeoutError:
            logger.warning(f"[astrbot_plugin_random_emoji_images] 获取 API {api_url} 超时。")
        except Exception as e:
            logger.warning(f"[astrbot_plugin_random_emoji_images] 解析 API {api_url} 响应失败: {e}")
        return None

    async def download_image_bytes(self, url: str) -> bytes | None:
        """使用插件的 session 下载图片数据 (忽略 SSL)"""
        if not self.session or self.session.closed:
            self.session = aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=False))

        if not url:
            return None

        try:
            async with self.session.get(url, timeout=API_REQUEST_TIMEOUT) as response:
                if response.status == 200:
                    return await response.read()
                else:
                    logger.warning(f"[astrbot_plugin_random_emoji_images] 下载图片失败 {url}, 状态码: {response.status}")
        except asyncio.TimeoutError:
            logger.warning(f"[astrbot_plugin_random_emoji_images] 下载图片 {url} 超时。")
        except Exception as e:
            logger.warning(f"[astrbot_plugin_random_emoji_images] 下载图片时发生错误 {url}: {e}")
        return None

    def get_sticker_from_local_dir(self, dir_path: str, category_key: str) -> bytes | None:
        """从指定目录（本地或缓存）随机获取一张图片"""
        try:
            # 尝试使用内存缓存
            file_list = self.category_cache.get(category_key)
            if file_list is None:
                # 如果内存缓存没有（比如缓存目录是刚创建的），重新扫描
                self.warm_up_local_cache(category_key, dir_path)
                file_list = self.category_cache.get(category_key, [])

            if not file_list:
                logger.warning(f"[astrbot_plugin_random_emoji_images] 目录 {dir_path} 为空或没有有效图片。")
                return None

            # 随机选择一张
            random_path = random.choice(file_list)
            with open(random_path, 'rb') as f:
                return f.read()
        except Exception as e:
            logger.error(f"[astrbot_plugin_random_emoji_images] 从本地/缓存目录 {dir_path} 读取文件失败: {e}")
            return None

    async def fetch_and_cache_one_sticker(self, config: NetworkStickerConfig) -> bytes | None:
        """
        [!!!] 核心网络逻辑：获取、缓存、失败则回退
        """
        cache_dir_path = os.path.join(self.data_dir, config["cache_dir"])

        try:
            # 1. 尝试网络获取
            url = await self.fetch_sticker_url(config["api_url"])
            if url:
                img_bytes = await self.download_image_bytes(url)
                if img_bytes:
                    # 2. 网络成功，写入缓存
                    # 使用 hash 作为文件名防止重复
                    file_hash = hashlib.sha256(img_bytes).hexdigest()
                    # 尝试从 URL 获取扩展名，失败则默认为 .png
                    ext = os.path.splitext(url.split('?')[0])[-1].lower()
                    if ext not in VALID_IMAGE_EXTENSIONS:
                        ext = ".png"

                    cache_file_path = os.path.join(cache_dir_path, f"{file_hash}{ext}")

                    if not os.path.exists(cache_file_path):
                        try:
                            with open(cache_file_path, 'wb') as f:
                                f.write(img_bytes)
                            # 更新内存缓存
                            cache_key = f"cache_{config['cache_dir']}"
                            if cache_key not in self.category_cache:
                                self.category_cache[cache_key] = []
                            self.category_cache[cache_key].append(cache_file_path)
                        except Exception as e:
                            logger.warning(f"[astrbot_plugin_random_emoji_images] 写入缓存文件 {cache_file_path} 失败: {e}")

                    return img_bytes
        except Exception as e:
            logger.error(f"[astrbot_plugin_random_emoji_images] fetch_and_cache_one_sticker 发生未知错误: {e}")

        # 3. 网络失败，触发回退
        logger.warning(f"[astrbot_plugin_random_emoji_images] 网络获取 {config['api_url']} 失败，尝试从缓存 {config['cache_dir']} 回退。")
        cache_key = f"cache_{config['cache_dir']}"  # 使用特定key区分本地和缓存
        return self.get_sticker_from_local_dir(cache_dir_path, cache_key)

    async def get_stickers(self, config: StickerConfig, num_images: int) -> List[bytes]:
        """
        [!!!] 核心协调器：根据配置类型分派任务
        """
        valid_image_bytes: List[bytes] = []

        if config["type"] == "local":
            # --- 本地逻辑 ---
            logger.info(f"[astrbot_plugin_random_emoji_images] 任务开始：从本地 {config['local_dir']} 获取 {num_images} 张图片。")
            local_dir_path = os.path.join(self.data_dir, config["local_dir"])
            for _ in range(num_images):
                img_bytes = self.get_sticker_from_local_dir(local_dir_path, config["local_dir"])
                if img_bytes:
                    valid_image_bytes.append(img_bytes)
            return valid_image_bytes

        else:
            # --- 网络逻辑 (带重试和回退) ---
            total_attempts = 0
            max_total_attempts = num_images * 3  # 总尝试次数

            try:
                async with asyncio.timeout(55.0):  # 55秒总预算
                    logger.info(
                        f"[astrbot_plugin_random_emoji_images] 任务开始：需要获取 {num_images} 张 {config['api_url']} 图片，最大尝试次数 {max_total_attempts}，总限时 55s。")

                    while len(valid_image_bytes) < num_images and total_attempts < max_total_attempts:
                        num_needed_now = num_images - len(valid_image_bytes)
                        tasks_to_run = []

                        for _ in range(num_needed_now):
                            if total_attempts < max_total_attempts:
                                tasks_to_run.append(self.fetch_and_cache_one_sticker(config))
                                total_attempts += 1
                            else:
                                break

                        if not tasks_to_run:
                            break

                        logger.info(
                            f"[astrbot_plugin_random_emoji_images] 正在并发获取 {len(tasks_to_run)} 张图片... (总尝试次数: {total_attempts}/{max_total_attempts})")
                        results = await asyncio.gather(*tasks_to_run)
                        new_bytes = [b for b in results if b]
                        valid_image_bytes.extend(new_bytes)

                        if len(valid_image_bytes) < num_images:
                            logger.info(
                                f"[astrbot_plugin_random_emoji_images] 本轮获取到 {len(new_bytes)} 张，总计 {len(valid_image_bytes)} 张。还需 {num_images - len(valid_image_bytes)} 张，继续尝试...")
                            await asyncio.sleep(0.5)

            except asyncio.TimeoutError:
                logger.warning(f"[astrbot_plugin_random_emoji_images] 插件 55 秒总预算超时！已拿到 {len(valid_image_bytes)} 张图片，将提前发送。")

            return valid_image_bytes

    @filter.llm_tool(name="get_random_stickers")
    async def get_random_stickers(self, event: AstrMessageEvent, category: str,
                                  num_images: int = 1):
        '''获取随机表情包。
        Args:
            category(string): 想要的表情包类型。必须是 "doro", "柴郡猫" 或 "memes" 之一。
            num_images(number): 想要的表情包数量。如果用户没说具体数量(如"doro表情包")，默认为1。如果用户说"几张"，请传入 3。
        '''

        logger.info(f"[astrbot_plugin_random_emoji_images] LLM 触发了 get_random_stickers 工具，类别: {category}, 请求数量: {num_images}")

        # 查找配置
        normalized_category = category.lower()
        config = STICKER_CONFIG.get(normalized_category)

        if not config:
            logger.warning(f"[astrbot_plugin_random_emoji_images] LLM 提供了未知的表情包类型: {category}")
            # [!!!] 动态生成支持的列表
            supported_categories = ", ".join(k for k in STICKER_CONFIG.keys() if k not in ["cheshire"])  # 隐藏别名
            yield event.plain_result(f"抱歉，我还不支持 {category} 类型的表情包。我目前支持: {supported_categories}")
            return

        # 校验数量
        max_limit = 10
        if num_images > max_limit:
            num_images_to_fetch = max_limit
        elif num_images <= 0:
            num_images_to_fetch = 1
        else:
            num_images_to_fetch = num_images

        # 委托给核心协调器
        valid_image_bytes = await self.get_stickers(config, num_images_to_fetch)

        # 检查最终结果
        if not valid_image_bytes:
            logger.warning("[astrbot_plugin_random_emoji_images] 经过所有努力（包括回退），仍然 0 张图片获取成功。")
            yield event.plain_result(f"【Sticker插件】无法从 {category} 获取表情包，请稍后再试。")
            return

        if len(valid_image_bytes) < num_images_to_fetch:
            logger.warning(
                f"[astrbot_plugin_random_emoji_images] 任务结束：请求 {num_images_to_fetch} 张，但最终只获取到 {len(valid_image_bytes)} 张。")
        else:
            logger.info(f"[astrbot_plugin_random_emoji_images] 任务成功：请求 {num_images_to_fetch} 张，成功获取 {len(valid_image_bytes)} 张。")

        # 发送图片 (使用 Base64)
        if len(valid_image_bytes) == 1:
            img_bytes = valid_image_bytes[0]
            base64_string = base64.b64encode(img_bytes).decode('utf-8')
            yield event.image_result(f"base64://{base64_string}")
        else:
            bot_uin = event.get_self_id()
            bot_name = "StickerBot"

            image_components: List[Image] = []
            for img_bytes in valid_image_bytes:
                base64_string = base64.b64encode(img_bytes).decode('utf-8')
                image_data_uri = f"base64://{base64_string}"
                image_components.append(Image(file=image_data_uri))

            if image_components:
                node = Node(
                    uin=bot_uin,
                    name=bot_name,
                    content=image_components
                )
                yield event.chain_result([node])
            else:
                yield event.plain_result("【Sticker插件】处理图片时发生未知错误。")

    async def terminate(self):
        """插件销毁时关闭 aiohttp session"""
        if self.session:
            await self.session.close()
            logger.info("[astrbot_plugin_random_emoji_images] 插件已卸载，session 已关闭。")