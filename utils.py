"""
通用工具模块
提供HTTP请求、延时等通用功能
"""
import time
import random
import logging
from typing import Optional
import requests
from requests.exceptions import RequestException, Timeout, ConnectionError

# 配置日志
logger = logging.getLogger(__name__)

# 默认请求头
DEFAULT_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
    'Accept-Encoding': 'gzip, deflate',
    'Connection': 'keep-alive',
    'Cache-Control': 'max-age=0',
    'Upgrade-Insecure-Requests': '1',
    'Sec-Fetch-Dest': 'document',
    'Sec-Fetch-Mode': 'navigate',
    'Sec-Fetch-Site': 'none',
}


def make_request(url: str, method: str = 'GET', headers: Optional[dict] = None, 
                 params: Optional[dict] = None, data: Optional[dict] = None,
                 timeout: int = 15, max_retries: int = 3) -> Optional[requests.Response]:
    """
    发送HTTP请求，包含重试机制
    
    Args:
        url: 请求URL
        method: HTTP方法（GET或POST）
        headers: 请求头
        params: URL参数
        data: POST数据
        timeout: 超时时间（秒）
        max_retries: 最大重试次数
    
    Returns:
        requests.Response对象，失败返回None
    """
    if headers is None:
        headers = DEFAULT_HEADERS.copy()
    
    for attempt in range(1, max_retries + 1):
        try:
            logger.info(f"请求URL: {url} (尝试 {attempt}/{max_retries})")
            
            # 创建会话以更好地管理连接
            session = requests.Session()
            
            if method.upper() == 'GET':
                response = session.get(
                    url, 
                    headers=headers, 
                    params=params, 
                    timeout=timeout,
                    allow_redirects=True
                )
            elif method.upper() == 'POST':
                response = session.post(
                    url, 
                    headers=headers, 
                    params=params, 
                    data=data, 
                    timeout=timeout,
                    allow_redirects=True
                )
            else:
                logger.error(f"不支持的HTTP方法: {method}")
                return None
            
            session.close()
            
            # 检查响应状态码
            if response.status_code == 200:
                logger.info(f"请求成功: {url}")
                response.encoding = response.apparent_encoding  # 自动检测编码
                return response
            elif response.status_code in [403, 404, 500]:
                logger.warning(f"请求失败，状态码: {response.status_code}, URL: {url}")
                return None
            else:
                logger.warning(f"异常状态码: {response.status_code}, URL: {url}")
                
        except Timeout:
            logger.warning(f"请求超时: {url} (尝试 {attempt}/{max_retries})")
        except ConnectionError as e:
            logger.warning(f"连接错误: {url} - {str(e)}")
        except RequestException as e:
            logger.error(f"请求异常: {url} - {str(e)}")
        
        # 重试前等待
        if attempt < max_retries:
            wait_time = random.uniform(2, 5)
            logger.info(f"等待 {wait_time:.2f} 秒后重试...")
            time.sleep(wait_time)
    
    logger.error(f"请求最终失败: {url}")
    return None


def random_delay(min_seconds: float = 1.0, max_seconds: float = 3.0):
    """
    随机延时，模拟人类浏览行为
    
    Args:
        min_seconds: 最小延时秒数
        max_seconds: 最大延时秒数
    """
    delay = random.uniform(min_seconds, max_seconds)
    logger.info(f"延时 {delay:.2f} 秒")
    time.sleep(delay)


def _find_chrome_binary():
    """
    查找 Chrome 浏览器可执行文件路径
    
    Returns:
        Chrome 可执行文件路径，未找到返回 None
    """
    import os
    import platform
    
    system = platform.system()
    
    if system == 'Windows':
        chrome_paths = [
            # 用户级安装路径（常见）
            os.path.expandvars(r'%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe'),
            os.path.expandvars(r'%PROGRAMFILES%\Google\Chrome\Application\chrome.exe'),
            os.path.expandvars(r'%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe'),
        ]
    elif system == 'Linux':
        chrome_paths = [
            '/usr/bin/google-chrome',
            '/usr/bin/google-chrome-stable',
            '/usr/bin/chromium-browser',
            '/usr/bin/chromium',
        ]
    else:  # macOS
        chrome_paths = [
            '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
        ]
    
    for path in chrome_paths:
        if os.path.exists(path):
            logger.info(f"找到 Chrome 浏览器: {path}")
            return path
    
    return None


def create_chrome_driver(headless: bool = True, extra_options: list = None):
    """
    创建 Selenium Chrome WebDriver（兼容本地开发 & GitHub Actions）
    
    自动检测运行环境，选择最合适的 ChromeDriver 初始化方式：
    - Linux（GitHub Actions）：使用系统安装的 chromedriver
    - Windows（本地开发）：优先使用 webdriver_manager，失败则回退
    
    Args:
        headless: 是否使用无头模式
        extra_options: 额外的 Chrome 启动参数列表
    
    Returns:
        selenium.webdriver.Chrome 实例，失败返回 None
    """
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
    except ImportError:
        logger.error("selenium 未安装，无法创建 Chrome Driver")
        return None

    options = Options()
    if headless:
        options.add_argument('--headless')
    options.add_argument('--disable-gpu')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--window-size=1920,1080')
    options.add_argument(f'user-agent={DEFAULT_HEADERS["User-Agent"]}')
    
    if extra_options:
        for opt in extra_options:
            options.add_argument(opt)
    
    # 禁用图片加载以提高速度
    prefs = {"profile.managed_default_content_settings.images": 2}
    options.add_experimental_option("prefs", prefs)
    
    # 设置 Chrome 浏览器路径
    chrome_binary = _find_chrome_binary()
    if chrome_binary:
        options.binary_location = chrome_binary

    # 策略0：优先使用项目内已经准备好的 ChromeDriver
    import os
    project_dir = os.path.dirname(os.path.abspath(__file__))
    local_driver_paths = [
        os.environ.get("CHROMEDRIVER_PATH"),
        os.path.join(
            project_dir,
            ".drivers",
            "chromedriver-mac-arm64",
            "chromedriver",
        ),
        os.path.join(
            project_dir,
            ".drivers",
            "chromedriver-mac-x64",
            "chromedriver",
        ),
    ]

    for driver_path in filter(None, local_driver_paths):
        if os.path.isfile(driver_path):
            try:
                logger.info(f"使用项目内 ChromeDriver: {driver_path}")
                driver = webdriver.Chrome(
                    service=Service(driver_path),
                    options=options,
                )
                driver.set_page_load_timeout(60)
                driver.set_script_timeout(30)
                logger.info("Chrome WebDriver 创建成功（项目内驱动）")
                return driver
            except Exception as e:
                logger.warning(f"项目内 ChromeDriver 启动失败: {e}")

    # 策略1: 先尝试让 Selenium Manager 自动处理（不指定 Service）
    # Selenium 4.6+ 内置 Selenium Manager，可自动下载匹配的 chromedriver
    try:
        logger.info("尝试使用 Selenium Manager 自动管理 ChromeDriver...")
        driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(60)
        driver.set_script_timeout(30)
        logger.info("Chrome WebDriver 创建成功（Selenium Manager）")
        return driver
    except Exception as e:
        logger.warning(f"Selenium Manager 失败: {e}，尝试手动指定 ChromeDriver...")
    
    # 策略2: 手动指定 ChromeDriver 路径
    service = _get_chrome_service()
    
    try:
        driver = webdriver.Chrome(service=service, options=options)
        driver.set_page_load_timeout(60)
        driver.set_script_timeout(30)
        logger.info("Chrome WebDriver 创建成功（手动指定）")
        return driver
    except Exception as e:
        logger.error(f"Chrome WebDriver 创建失败: {e}")
        return None


def _get_chrome_service():
    """
    获取 Chrome Service（自动适配运行环境）
    
    Returns:
        selenium.webdriver.chrome.service.Service 实例，或 None（让 Selenium Manager 自动处理）
    """
    from selenium.webdriver.chrome.service import Service
    import platform
    import os
    
    system = platform.system()
    
    # Linux 环境（GitHub Actions）：使用系统安装的 chromedriver
    if system == 'Linux':
        common_paths = [
            '/usr/local/bin/chromedriver',
            '/usr/bin/chromedriver',
            '/usr/lib/chromium-browser/chromedriver',
        ]
        for path in common_paths:
            if os.path.exists(path):
                logger.info(f"使用系统 ChromeDriver: {path}")
                return Service(path)
        # 回退：使用 PATH 中的 chromedriver
        logger.info("未找到系统 ChromeDriver 路径，使用 PATH 中的 chromedriver")
        return Service('chromedriver')
    
    # Windows/其他环境
    # 1. 优先尝试 webdriver_manager
    try:
        from webdriver_manager.chrome import ChromeDriverManager
        logger.info("使用 webdriver_manager 管理 ChromeDriver")
        driver_path = ChromeDriverManager().install()
        if driver_path:
            return Service(driver_path)
    except Exception as e:
        logger.warning(f"webdriver_manager 失败: {e}")
    
    # 2. 尝试从 .wdm 缓存目录查找 chromedriver
    wdm_cache_paths = [
        os.path.join(os.getcwd(), '.wdm', 'drivers', 'chromedriver'),
        os.path.expanduser('~/.wdm/drivers/chromedriver'),
    ]
    for cache_base in wdm_cache_paths:
        if os.path.exists(cache_base):
            # 遍历版本目录查找 chromedriver.exe
            for root, dirs, files in os.walk(cache_base):
                if 'chromedriver.exe' in files:
                    driver_path = os.path.join(root, 'chromedriver.exe')
                    logger.info(f"使用 .wdm 缓存的 ChromeDriver: {driver_path}")
                    return Service(driver_path)
    
    # 3. 回退：使用 PATH 中的 chromedriver
    logger.warning("未找到缓存的 ChromeDriver，尝试使用 PATH 中的 chromedriver")
    return Service('chromedriver')


def normalize_url(base_url: str, relative_url: str) -> str:
    """
    将相对URL转换为绝对URL
    
    Args:
        base_url: 基础URL
        relative_url: 相对URL
    
    Returns:
        绝对URL
    """
    if relative_url.startswith('http'):
        return relative_url
    
    # 移除开头的斜杠
    if relative_url.startswith('/'):
        relative_url = relative_url[1:]
    
    # 确保base_url以斜杠结尾
    if not base_url.endswith('/'):
        base_url += '/'
    
    return base_url + relative_url
