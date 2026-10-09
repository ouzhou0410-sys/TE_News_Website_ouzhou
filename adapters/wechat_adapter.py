"""
微信公众号文章适配器
支持多种抓取策略：第三方API、搜狗微信搜索、百度搜索
推荐使用第三方API（次幂数据）获取公众号文章
"""
import re
import time
import random
import logging
import requests
from typing import List, Optional
from datetime import datetime, timedelta
from urllib.parse import quote, urljoin

from adapters.base_adapter import BaseSiteAdapter
from models.article import Article
from utils import create_chrome_driver, DEFAULT_HEADERS

logger = logging.getLogger(__name__)

# 尝试导入依赖
try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False
    logger.error("beautifulsoup4 未安装")

try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.common.exceptions import TimeoutException, NoSuchElementException
    SELENIUM_AVAILABLE = True
except ImportError:
    SELENIUM_AVAILABLE = False
    logger.error("selenium 未安装")


class WechatAdapter(BaseSiteAdapter):
    """微信公众号文章适配器（多源抓取策略）"""

    @property
    def site_name(self) -> str:
        return "wechat"

    def __init__(
        self,
        keywords: List[str],
        account_name: str = "中国汽车报",
        max_articles: int = 50,
        min_date: str = None,
        date_mode: str = "yesterday",
        max_date: str = None,
        app_id: str = None,  # 次幂数据AppID
        secret: str = None,  # 次幂数据Secret
    ):
        """
        初始化微信公众号适配器

        Args:
            keywords: 关键词列表
            account_name: 目标公众号名称
            max_articles: 最大抓取文章数量
            min_date: 最小日期（YYYY-MM-DD），默认为昨天
            date_mode: 日期筛选模式
            max_date: 最大日期（YYYY-MM-DD）
            app_id: 次幂数据AppID
            secret: 次幂数据Secret
        """
        # 如果未指定日期，默认抓取昨天的文章
        if min_date is None:
            yesterday = datetime.now() - timedelta(days=1)
            min_date = yesterday.strftime("%Y-%m-%d")

        super().__init__(keywords, max_articles, min_date, date_mode, max_date)
        self.account_name = account_name
        self.driver = None
        self.sogou_base_url = "https://weixin.sogou.com/weixin"
        self.baidu_base_url = "https://www.baidu.com/s"
        self.app_id = app_id
        self.secret = secret
        self.access_token = None
        # 次幂数据API基础URL
        self.cimidata_base_url = "https://api.cimidata.com"

    def _init_driver(self):
        """初始化 Selenium WebDriver"""
        if self.driver:
            return True

        if not SELENIUM_AVAILABLE:
            logger.error("Selenium 不可用，无法抓取微信公众号文章")
            return False

        logger.info("正在创建 Chrome WebDriver...")
        self.driver = create_chrome_driver(
            headless=True,
            extra_options=[
                '--disable-blink-features=AutomationControlled',
                '--disable-infobars',
                '--lang=zh-CN',
            ]
        )

        if not self.driver:
            logger.error("Chrome WebDriver 创建失败")
            return False

        # 设置反检测
        self.driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
            "source": """
                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                window.navigator.chrome = {runtime: {}};
            """
        })

        logger.info("Chrome WebDriver 创建成功")
        return True

    def _close_driver(self):
        """关闭 WebDriver"""
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None

    def _get_access_token(self) -> Optional[str]:
        """
        获取次幂数据access_token
        """
        if self.access_token:
            return self.access_token
            
        if not self.app_id or not self.secret:
            logger.warning("未配置AppID或Secret")
            return None
            
        try:
            url = f"{self.cimidata_base_url}/api/v2/token"
            data = {
                'appid': self.app_id,
                'secret': self.secret,
            }
            
            headers = {
                'User-Agent': DEFAULT_HEADERS['User-Agent'],
                'Accept': 'application/json',
                'Content-Type': 'application/json',
            }
            
            logger.info("正在获取次幂数据access_token...")
            response = requests.post(url, json=data, headers=headers, timeout=30)
            
            if response.status_code == 200:
                result = response.json()
                if result.get('code') == 200:
                    self.access_token = result.get('data', {}).get('access_token')
                    logger.info("✓ 获取access_token成功")
                    return self.access_token
                else:
                    logger.error(f"获取token失败: {result.get('msg')}")
                    return None
            else:
                logger.error(f"获取token请求失败，状态码: {response.status_code}")
                return None
                
        except Exception as e:
            logger.error(f"获取token异常: {e}")
            return None
    
    def _fetch_via_third_party_api(self) -> List[Article]:
        """
        策略0：使用第三方API（次幂数据）获取公众号文章
        API文档：https://www.cimidata.com/api-service
        """
        articles = []
        
        try:
            # 步骤1：获取access_token
            token = self._get_access_token()
            if not token:
                logger.warning("无法获取access_token，跳过第三方API")
                return articles
            
            # 步骤2：先通过公众号名称获取biz参数
            logger.info(f"正在查询公众号 [{self.account_name}] 的biz参数...")
            biz = self._get_wechat_biz_by_name(self.account_name)
            
            if not biz:
                logger.warning(f"未能获取公众号 [{self.account_name}] 的biz参数")
                return articles
            
            logger.info(f"获取到biz: {biz}")
            
            # 步骤3：获取公众号历史文章列表
            logger.info(f"正在获取公众号文章列表...")
            article_list = self._get_article_list_from_api(biz, token)
            
            if not article_list:
                logger.warning("API未返回文章列表")
                return articles
            
            # 步骤3：转换为Article对象
            for item in article_list:
                try:
                    article = Article(
                        title=item.get('title', '')[:200],
                        publish_time=item.get('published_at', ''),
                        url=item.get('content_url', ''),
                        source=self.account_name,
                        category="微信公众号",
                    )
                    
                    # 日期过滤
                    if self.min_date and article.publish_time:
                        try:
                            pub_date = datetime.fromisoformat(article.publish_time.replace('Z', '+00:00'))
                            target_date = datetime.strptime(self.min_date, "%Y-%m-%d")
                            
                            if self.date_mode == "yesterday":
                                if pub_date.date() != target_date.date():
                                    continue
                            elif self.date_mode == "last_7_days":
                                if pub_date.date() < target_date.date():
                                    continue
                            elif self.date_mode == "last_30_days":
                                if pub_date.date() < target_date.date():
                                    continue
                        except (ValueError, AttributeError) as e:
                            logger.debug(f"日期解析失败: {e}")
                            continue
                    
                    articles.append(article)
                    logger.info(f"  找到文章: {article.title[:50]} | 发布时间: {article.publish_time}")
                    
                    if len(articles) >= self.max_articles * 2:
                        break
                        
                except Exception as e:
                    logger.debug(f"转换文章数据失败: {e}")
                    continue
            
            logger.info(f"第三方API共获取 {len(articles)} 篇文章")
            return articles
            
        except Exception as e:
            logger.error(f"第三方API调用失败: {e}")
            return articles
    
    def _get_wechat_biz_by_name(self, account_name: str) -> Optional[str]:
        """
        通过公众号名称获取biz参数
        优先从预配置映射表获取，失败则尝试API搜索
        """
        # 预配置的biz映射表（请根据实际情况更新）
        biz_mapping = {
            "中国汽车报": "MzA3MDU4NTYyOQ==",  # 需要替换为真实biz
        }
        
        # 先从映射表获取
        if account_name in biz_mapping:
            logger.info(f"从映射表获取到 [{account_name}] 的biz: {biz_mapping[account_name]}")
            return biz_mapping[account_name]
        
        # TODO: 如果映射表中没有，可以尝试调用次幂数据的搜索接口
        # GET https://api.cimidata.com/v1/search/account?q={account_name}&key={api_key}
        logger.warning(f"未在映射表中找到 [{account_name}] 的biz，请手动添加")
        return None
    
    def _get_article_list_from_api(self, biz: str, token: str, count: int = 50) -> List[dict]:
        """
        从第三方API获取文章列表
        
        Args:
            biz: 公众号biz参数
            token: access_token
            count: 获取文章数量
            
        Returns:
            文章列表
        """
        try:
            # 次幂数据API接口
            url = f"{self.cimidata_base_url}/api/v2/wechat/articles"
            params = {
                'biz': biz,
                'count': count,
                'access_token': token,
            }
            
            headers = {
                'User-Agent': DEFAULT_HEADERS['User-Agent'],
                'Accept': 'application/json',
            }
            
            logger.info(f"调用API: {url}")
            response = requests.get(url, params=params, headers=headers, timeout=30)
            
            if response.status_code == 200:
                data = response.json()
                if data.get('code') == 200:
                    return data.get('data', {}).get('items', [])
                else:
                    logger.warning(f"API返回错误: {data.get('msg')}")
                    return []
            else:
                logger.warning(f"API请求失败，状态码: {response.status_code}")
                return []
                
        except Exception as e:
            logger.error(f"API请求异常: {e}")
            return []

    def fetch_article_list(self) -> List[Article]:
        """
        获取文章列表，优先使用第三方API

        流程：
        1. 优先尝试第三方API（次幂数据）
        2. 失败则尝试搜狗微信搜索
        3. 最后尝试百度搜索
        """
        articles = []

        try:
            # 策略0：优先使用第三方API（如果配置了AppID和Secret）
            if self.app_id and self.secret:
                logger.info(f"策略0：使用第三方API获取 [{self.account_name}] 的文章")
                articles = self._fetch_via_third_party_api()
                if articles:
                    logger.info(f"第三方API成功获取 {len(articles)} 篇文章")
                    return articles
                else:
                    logger.warning("第三方API未获取到文章，尝试其他策略")

            # 需要Selenium的策略
            if not self._init_driver():
                return articles

            # 策略1：先搜索公众号，进入公众号主页获取文章列表
            logger.info(f"策略1：搜索公众号 [{self.account_name}] 并获取其文章列表")
            articles = self._fetch_via_account_page()

            if not articles:
                # 策略2：直接搜索文章，按公众号名称过滤
                logger.info("策略1未获取到文章，尝试策略2：搜狗直接搜索文章")
                articles = self._fetch_via_article_search()
            
            if not articles:
                # 策略3：使用百度搜索微信文章
                logger.info("策略2未获取到文章，尝试策略3：百度搜索微信文章")
                articles = self._fetch_via_baidu_search()

            logger.info(f"共获取到 {len(articles)} 篇候选文章")
            return articles

        except Exception as e:
            logger.error(f"获取文章列表失败: {e}")
            return articles
        finally:
            self._close_driver()

    def _fetch_via_account_page(self) -> List[Article]:
        """
        策略1：先找到公众号，再从其主页获取文章列表
        """
        articles = []

        try:
            # 步骤1：搜索公众号（type=1 表示搜索公众号）
            search_url = f"{self.sogou_base_url}?type=1&query={quote(self.account_name)}&ie=utf8"
            logger.info(f"搜索公众号: {search_url}")

            self.driver.get(search_url)
            time.sleep(random.uniform(3, 5))

            # 检查是否触发验证码
            if self._check_captcha():
                logger.warning("搜狗触发了验证码，等待人工处理或跳过...")
                return articles

            # 步骤2：在搜索结果中找到目标公众号
            page_source = self.driver.page_source
            soup = BeautifulSoup(page_source, 'html.parser')

            # 查找公众号链接
            # 搜狗搜索结果中，公众号通常在 .gzh-box 或 .account 元素中
            account_links = soup.select('div.gzh-box2 a[href*="gzh"]')
            if not account_links:
                # 尝试其他选择器
                account_links = soup.select('div.txt-box a[href]')

            target_account_url = None
            for link in account_links:
                link_text = link.get_text(strip=True)
                if self.account_name in link_text:
                    href = link.get('href', '')
                    if href:
                        target_account_url = href if href.startswith('http') else urljoin(self.sogou_base_url, href)
                        logger.info(f"找到公众号: {link_text}, URL: {target_account_url}")
                        break

            if not target_account_url:
                logger.warning(f"未找到公众号 [{self.account_name}] 的链接")
                return articles

            # 步骤3：访问公众号文章列表页
            self.driver.get(target_account_url)
            time.sleep(random.uniform(3, 5))

            if self._check_captcha():
                logger.warning("访问公众号页面时触发验证码")
                return articles

            # 步骤4：解析文章列表
            page_source = self.driver.page_source
            soup = BeautifulSoup(page_source, 'html.parser')

            # 搜狗公众号文章列表通常在特定容器中
            article_items = soup.select('div.weui_media_box, div.weixin-article, ul.news-list li, div.txt-box')

            if not article_items:
                # 尝试更通用的选择器
                article_items = soup.select('a[href*="mp.weixin.qq.com"]')
                logger.info(f"使用通用选择器找到 {len(article_items)} 个文章链接")

            for item in article_items:
                try:
                    article = self._parse_article_item(item)
                    if article:
                        articles.append(article)
                        logger.info(f"  找到文章: {article.title[:50]}")
                except Exception as e:
                    logger.debug(f"解析文章项失败: {e}")
                    continue

        except Exception as e:
            logger.error(f"策略1执行失败: {e}")

        return articles

    def _fetch_via_article_search(self) -> List[Article]:
        """
        策略2：直接搜索文章，按公众号名称过滤
        """
        articles = []
        max_pages = 5  # 最多翻5页

        try:
            for page in range(1, max_pages + 1):
                # type=2 表示搜索文章
                search_url = (
                    f"{self.sogou_base_url}?type=2&query={quote(self.account_name)}"
                    f"&ie=utf8&page={page}&s_from=input"
                )
                logger.info(f"搜索文章第 {page} 页: {search_url}")

                self.driver.get(search_url)
                time.sleep(random.uniform(3, 6))

                if self._check_captcha():
                    logger.warning(f"第 {page} 页触发验证码，停止搜索")
                    break

                page_source = self.driver.page_source
                soup = BeautifulSoup(page_source, 'html.parser')

                # 解析搜索结果列表
                # 搜狗微信搜索结果通常在 ul.news-list > li 或 div.txt-box 中
                result_items = soup.select('ul.news-list > li')
                if not result_items:
                    result_items = soup.select('div.txt-box')
                if not result_items:
                    # 更通用的选择器
                    result_items = soup.select('div[class*="result"], div[class*="item"]')

                if not result_items:
                    logger.info(f"第 {page} 页没有找到搜索结果")
                    break

                page_has_target = False

                for item in result_items:
                    try:
                        # 提取文章信息
                        article = self._parse_search_result_item(item)
                        if not article:
                            continue

                        # 检查是否来自目标公众号
                        if article.author and self.account_name not in article.author:
                            continue

                        page_has_target = True
                        articles.append(article)
                        logger.info(f"  找到文章: {article.title[:50]} | 来源: {article.author}")

                        if len(articles) >= self.max_articles * 2:
                            break

                    except Exception as e:
                        logger.debug(f"解析搜索结果失败: {e}")
                        continue

                if not page_has_target:
                    logger.info(f"第 {page} 页没有来自 [{self.account_name}] 的文章")

                if len(articles) >= self.max_articles * 2:
                    break

                # 翻页延迟
                time.sleep(random.uniform(2, 4))

        except Exception as e:
            logger.error(f"策略2执行失败: {e}")

        return articles

    def _fetch_via_baidu_search(self) -> List[Article]:
        """
        策略3：使用百度搜索微信公众号文章
        搜索语法: "公众号名称" site:mp.weixin.qq.com
        """
        articles = []
        max_pages = 5  # 最多翻5页

        try:
            for page in range(0, max_pages):
                # 百度搜索语法：site:mp.weixin.qq.com "中国汽车报"
                search_query = f'site:mp.weixin.qq.com "{self.account_name}"'
                # 百度分页参数：pn=0, pn=10, pn=20...
                search_url = f"{self.baidu_base_url}?wd={quote(search_query)}&pn={page * 10}"
                
                logger.info(f"百度搜索第 {page + 1} 页: {search_url}")

                self.driver.get(search_url)
                time.sleep(random.uniform(3, 6))

                page_source = self.driver.page_source
                soup = BeautifulSoup(page_source, 'html.parser')

                # 百度搜索结果通常在 div.result 或 div.c-container 中
                result_items = soup.select('div.result, div.c-container')
                
                if not result_items:
                    logger.info(f"第 {page + 1} 页没有找到搜索结果")
                    break

                page_has_target = False

                for item in result_items:
                    try:
                        article = self._parse_baidu_result_item(item)
                        if not article:
                            continue

                        page_has_target = True
                        articles.append(article)
                        logger.info(f"  找到文章: {article.title[:50]} | URL: {article.url[:80]}")

                        if len(articles) >= self.max_articles * 2:
                            break

                    except Exception as e:
                        logger.debug(f"解析百度搜索结果失败: {e}")
                        continue

                if not page_has_target:
                    logger.info(f"第 {page + 1} 页没有找到微信文章")

                if len(articles) >= self.max_articles * 2:
                    break

                # 翻页延迟
                time.sleep(random.uniform(2, 4))

        except Exception as e:
            logger.error(f"策略3（百度搜索）执行失败: {e}")

        return articles

    def _parse_baidu_result_item(self, item) -> Optional[Article]:
        """从百度搜索结果项中解析微信文章"""
        try:
            # 提取标题和链接
            title_link = item.find('a', href=True)
            if not title_link:
                return None

            title = title_link.get_text(strip=True)
            if not title or len(title) < 4:
                return None

            href = title_link.get('href', '')
            if not href:
                return None

            # 检查是否是微信文章链接
            # 百度会跳转，需要检查真实URL或标题特征
            is_wechat = (
                'mp.weixin.qq.com' in href or 
                'weixin' in href.lower() or
                '微信' in item.get_text()
            )
            
            if not is_wechat:
                return None

            # 提取摘要
            abstract = None
            abstract_elem = item.find('span', class_='content-right_8Zs40') or item.find('div', class_='c-abstract')
            if abstract_elem:
                abstract = abstract_elem.get_text(strip=True)

            # 提取发布时间
            pub_time = None
            time_elem = item.find('span', class_=re.compile(r'c-color-gray2|c-font-normal'))
            if time_elem:
                pub_time = time_elem.get_text(strip=True)

            return Article(
                title=title[:200],
                publish_time=pub_time,
                author=self.account_name,
                url=href,
                source=self.account_name,
                category="微信公众号",
            )

        except Exception as e:
            logger.debug(f"解析百度搜索结果失败: {e}")
            return None

    def _parse_article_item(self, item) -> Optional[Article]:
        """从公众号主页的文章项中解析文章"""
        try:
            # 尝试提取标题和链接
            link = item if item.name == 'a' else item.find('a', href=True)
            if not link:
                return None

            title = link.get_text(strip=True)
            if not title or len(title) < 4:
                return None

            href = link.get('href', '')
            if not href:
                return None

            # 构造完整URL
            if href.startswith('/'):
                href = urljoin("https://weixin.sogou.com", href)

            # 提取发布时间（如果有）
            pub_time = None
            time_elem = item.find('span', class_=re.compile(r'time|date'))
            if time_elem:
                pub_time = time_elem.get_text(strip=True)
            else:
                # 尝试从脚本或属性中提取时间戳
                script = item.find('script')
                if script:
                    ts_match = re.search(r"timeConvert\('(\d+)'\)", script.string or '')
                    if ts_match:
                        timestamp = int(ts_match.group(1))
                        pub_time = datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d")

            return Article(
                title=title[:200],
                publish_time=pub_time,
                url=href,
                source=self.account_name,
                category="微信公众号",
            )

        except Exception as e:
            logger.debug(f"解析文章项失败: {e}")
            return None

    def _parse_search_result_item(self, item) -> Optional[Article]:
        """从搜索结果项中解析文章"""
        try:
            # 提取标题和链接
            title_link = item.find('a', href=True)
            if not title_link:
                return None

            title = title_link.get_text(strip=True)
            if not title or len(title) < 4:
                return None

            href = title_link.get('href', '')
            if not href:
                return None

            if href.startswith('/'):
                href = urljoin("https://weixin.sogou.com", href)

            # 提取公众号名称（来源）
            author = None
            author_elem = item.find('a', class_=re.compile(r'account|gzh'))
            if author_elem:
                author = author_elem.get_text(strip=True)
            else:
                # 尝试从 data 属性或其他元素中提取
                account_elem = item.select_one('div.s-p a, span.all-time-y2, a[href*="gzh"]')
                if account_elem:
                    author = account_elem.get_text(strip=True)

            # 提取摘要（可选）
            abstract = None
            abstract_elem = item.find('p', class_=re.compile(r'txt-info|abstract'))
            if abstract_elem:
                abstract = abstract_elem.get_text(strip=True)

            # 提取发布时间
            pub_time = None
            time_elem = item.find('span', class_=re.compile(r'time|all-time'))
            if time_elem:
                time_text = time_elem.get_text(strip=True)
                # 尝试转换时间戳
                ts_match = re.search(r"(\d{10,})", time_text)
                if ts_match:
                    timestamp = int(ts_match.group(1))
                    pub_time = datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")
                else:
                    pub_time = time_text

            # 尝试从 script 标签中提取时间
            if not pub_time:
                scripts = item.find_all('script')
                for script in scripts:
                    script_text = script.string or ''
                    ts_match = re.search(r"timeConvert\('(\d+)'\)", script_text)
                    if ts_match:
                        timestamp = int(ts_match.group(1))
                        pub_time = datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")
                        break

            return Article(
                title=title[:200],
                publish_time=pub_time,
                author=author,
                url=href,
                source=self.account_name if (author and self.account_name in author) else (author or "Unknown"),
                category="微信公众号",
            )

        except Exception as e:
            logger.debug(f"解析搜索结果失败: {e}")
            return None

    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        """
        获取文章详情（正文内容）

        搜狗返回的链接会跳转到 mp.weixin.qq.com 的真实文章页
        """
        try:
            logger.info(f"获取文章详情: {article.title[:50]}")

            self.driver.get(article.url)
            time.sleep(random.uniform(2, 4))

            # 检查是否需要跳转
            current_url = self.driver.current_url
            if 'mp.weixin.qq.com' in current_url or 'mp.weixin.qq.com' in (article.url or ''):
                logger.info(f"文章真实URL: {current_url}")
                article.url = current_url

            page_source = self.driver.page_source
            soup = BeautifulSoup(page_source, 'html.parser')

            # 提取正文内容
            content = self._extract_article_content(soup)
            if content:
                article.content = content
            else:
                logger.warning(f"未能提取正文: {article.title[:50]}")
                return None

            # 从详情页补充发布时间
            if not article.publish_time:
                pub_time = self._extract_publish_time(soup)
                if pub_time:
                    article.publish_time = pub_time

            # 提取作者
            if not article.author:
                author = self._extract_author(soup)
                if author:
                    article.author = author

            return article

        except Exception as e:
            logger.error(f"获取文章详情失败: {article.url} - {e}")
            return None

    def _extract_article_content(self, soup: BeautifulSoup) -> Optional[str]:
        """从微信文章页面提取正文纯文本"""
        # 微信文章正文通常在 #js_content 容器中
        content_div = soup.find('div', id='js_content')
        if not content_div:
            # 尝试其他选择器
            content_div = soup.find('div', class_=re.compile(r'rich_media_content'))
        if not content_div:
            content_div = soup.find('div', id='page-content')

        if not content_div:
            logger.warning("未找到正文容器")
            return None

        # 移除脚本和样式标签
        for tag in content_div.find_all(['script', 'style', 'iframe']):
            tag.decompose()

        # 提取纯文本
        text = content_div.get_text(separator='\n', strip=True)

        # 清理多余空行
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        clean_text = '\n'.join(lines)

        if len(clean_text) < 20:
            logger.warning(f"正文过短 ({len(clean_text)} 字符)，可能提取失败")
            return None

        return clean_text

    def _extract_publish_time(self, soup: BeautifulSoup) -> Optional[str]:
        """从微信文章页面提取发布时间"""
        # 微信文章的发布时间通常在 #publish_time 或特定元素中
        time_elem = soup.find('em', id='publish_time')
        if time_elem:
            return time_elem.get_text(strip=True)

        # 尝试从 meta 标签中提取
        meta_time = soup.find('meta', property='article:published_time')
        if meta_time:
            return meta_time.get('content', '')

        # 尝试从 script 中提取时间戳
        scripts = soup.find_all('script')
        for script in scripts:
            script_text = script.string or ''
            # 微信文章中的时间戳变量
            ts_match = re.search(r'var\s+ct\s*=\s*"(\d+)"', script_text)
            if ts_match:
                timestamp = int(ts_match.group(1))
                return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")
            ts_match = re.search(r'createTime\s*=\s*"([^"]+)"', script_text)
            if ts_match:
                return ts_match.group(1)

        return None

    def _extract_author(self, soup: BeautifulSoup) -> Optional[str]:
        """从微信文章页面提取作者/公众号名称"""
        # 公众号名称通常在特定元素中
        account_elem = soup.find('a', id='js_name') or soup.find('span', class_='rich_media_meta_nickname')
        if account_elem:
            return account_elem.get_text(strip=True)

        # 尝试 meta 标签
        meta_author = soup.find('meta', attrs={'name': 'author'})
        if meta_author:
            return meta_author.get('content', '')

        return None

    def _check_captcha(self) -> bool:
        """检查是否触发了搜狗验证码"""
        try:
            page_source = self.driver.page_source
            captcha_indicators = [
                '请输入验证码',
                'antispider',
                '验证',
                'captcha',
                '请输入下面验证码',
            ]
            for indicator in captcha_indicators:
                if indicator in page_source:
                    logger.warning(f"检测到验证码页面 (包含: {indicator})")
                    return True
        except Exception:
            pass
        return False

    def run(self) -> List[Article]:
        """
        重写 run 方法，确保正确管理 WebDriver 生命周期
        """
        logger.info(f"开始爬取微信公众号: {self.account_name}")
        articles = []

        try:
            # 1. 获取文章列表（内部会初始化/关闭 driver）
            raw_articles = self.fetch_article_list()
            logger.info(f"获取到 {len(raw_articles)} 篇候选文章")

            # 2. 逐个获取详情（需要重新初始化 driver）
            if raw_articles and self._init_driver():
                for idx, article in enumerate(raw_articles):
                    if len(articles) >= self.max_articles:
                        logger.info(f"已达到最大文章数限制: {self.max_articles}")
                        break

                    logger.info(f"正在处理第 {idx + 1}/{len(raw_articles)} 篇文章: {article.title[:50]}")

                    try:
                        detailed_article = self.fetch_article_detail(article)
                        if detailed_article and detailed_article.content:
                            # 日期过滤
                            if self.min_date:
                                publish_date = detailed_article.parse_publish_date()
                                if publish_date:
                                    target_date = datetime.strptime(self.min_date, "%Y-%m-%d")
                                    publish_date_date = publish_date.date()
                                    target_date_date = target_date.date()

                                    if self.date_mode == "last_30_days":
                                        if publish_date_date < target_date_date:
                                            logger.debug(f"文章日期 {detailed_article.publish_time} 早于 {self.min_date}，跳过")
                                            continue
                                    elif self.date_mode == "last_week":
                                        if publish_date_date < target_date_date:
                                            continue
                                        if self.max_date:
                                            max_date_obj = datetime.strptime(self.max_date, "%Y-%m-%d").date()
                                            if publish_date_date > max_date_obj:
                                                continue
                                    else:
                                        if publish_date_date != target_date_date:
                                            logger.debug(f"文章日期 {detailed_article.publish_time} 不是 {self.min_date}，跳过")
                                            continue

                            articles.append(detailed_article)
                            logger.info(f"✓ 成功获取: {detailed_article.title[:50]}")
                        else:
                            logger.warning(f"未能获取正文: {article.title[:50]}")
                    except Exception as e:
                        logger.error(f"获取文章详情失败: {article.url} - {e}")
                        continue

        except Exception as e:
            logger.error(f"微信公众号 [{self.account_name}] 爬取过程出错: {e}")
        finally:
            self._close_driver()

        logger.info(f"微信公众号 [{self.account_name}] 爬取完成，共获取 {len(articles)} 篇有效文章")
        return articles
