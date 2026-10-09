"""
汽车商业评论 (inabr) 适配器
针对 https://inabr.com/topic/all 栏目的爬取
支持滚动加载动态内容
"""
import requests
import logging
from typing import List, Optional
from datetime import datetime
import time
import random
import re
from bs4 import BeautifulSoup

from adapters.base_adapter import BaseSiteAdapter
from models.article import Article
from utils import DEFAULT_HEADERS

logger = logging.getLogger(__name__)

# 尝试导入 Selenium
try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from webdriver_manager.chrome import ChromeDriverManager
    from selenium.webdriver.chrome.service import Service
    SELENIUM_AVAILABLE = True
except ImportError:
    SELENIUM_AVAILABLE = False
    logger.warning("Selenium 未安装，将使用普通请求模式（不支持滚动加载）")

from utils import create_chrome_driver


class InabrAdapter(BaseSiteAdapter):
    """汽车商业评论站点适配器"""

    @property
    def site_name(self) -> str:
        return "inabr"

    def __init__(self, keywords: List[str], max_articles: int = 200, min_date: str = "2026-05-27", use_selenium: bool = True, scroll_times: int = 30):
        super().__init__(keywords, max_articles, min_date)
        self.base_url = "https://inabr.com"
        self.target_url = "https://inabr.com/topic/all"
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        
        # Selenium 配置 - 默认启用以支持滚动加载
        self.use_selenium = use_selenium and SELENIUM_AVAILABLE
        self.scroll_times = scroll_times  # 滚动次数（默认5次）
        self.driver = None

    def fetch_article_list(self) -> List[Article]:
        """从汽车商业评论栏目列表页解析文章，支持滚动加载"""
        articles = []
        logger.info(f"开始从汽车商业评论抓取文章列表: {self.target_url}")
        
        try:
            if self.use_selenium:
                # 使用 Selenium 滚动加载
                html_content = self._scroll_and_load_page()
            else:
                # 使用普通请求（仅获取初始页面内容）
                logger.warning("未启用Selenium，仅能获取初始页面的文章")
                resp = self.session.get(self.target_url, timeout=10)
                resp.encoding = 'UTF-8'
                html_content = resp.text
            
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # 查找所有 articleItem 元素
            article_items = soup.find_all('li', class_='articleItem')
            logger.info(f"找到 {len(article_items)} 个文章项")
            
            for item in article_items:
                if len(articles) >= self.max_articles * 2:
                    break
                
                try:
                    # 只提取标题。articleItem_con 同时包含 h5 标题和 p 导语，
                    # 直接对整个容器调用 get_text() 会把两者拼接在一起。
                    title_elem = item.find('div', class_='articleItem_con')
                    if not title_elem:
                        continue

                    heading_elem = title_elem.find('h5')
                    if heading_elem:
                        title = heading_elem.get_text(" ", strip=True)
                    else:
                        # 页面结构异常时优先使用列表图片的 alt（站点也写入纯标题），
                        # 不再读取整个 articleItem_con，避免把导语混入标题。
                        image_elem = item.find('img', alt=True)
                        title = image_elem.get('alt', '').strip() if image_elem else ''
                    
                    if not title or len(title) < 5:
                        continue
                    
                    # 提取作者和时间信息
                    info_elem = item.find('div', class_='articleItem_cur')
                    publish_time = None
                    if info_elem:
                        info_text = info_elem.get_text(strip=True)
                        # 尝试匹配日期格式
                        date_match = re.search(r'(\d{4}-\d{2}-\d{2})', info_text)
                        if date_match:
                            publish_time = date_match.group(1)
                        elif '今天' in info_text:
                            # 处理"今天 HH:MM"格式
                            time_match = re.search(r'今天\s+(\d{2}:\d{2})', info_text)
                            if time_match:
                                from datetime import datetime
                                today = datetime.now().strftime("%Y-%m-%d")
                                publish_time = f"{today} {time_match.group(1)}"
                            else:
                                publish_time = datetime.now().strftime("%Y-%m-%d")
                    
                    # 提取链接
                    link_elem = item.find('a', href=True)
                    if not link_elem:
                        continue
                    
                    href = link_elem.get('href', '')
                    if not href:
                        continue
                    
                    # 处理相对链接
                    if href.startswith('/'):
                        full_url = self.base_url + href
                    elif href.startswith('http'):
                        full_url = href
                    else:
                        full_url = f"{self.base_url}/{href}"
                    
                    # 去重检查
                    if any(a.url == full_url for a in articles):
                        continue
                    
                    article = Article(
                        title=title[:200],
                        publish_time=publish_time or datetime.now().strftime("%Y-%m-%d"),
                        url=full_url,
                        category="全部",
                        source="汽车商业评论"
                    )
                    articles.append(article)
                    
                except Exception as e:
                    logger.debug(f"处理单个文章项失败: {e}")
                    continue
            
            logger.info(f"成功解析 {len(articles)} 篇文章")
            time.sleep(random.uniform(1.0, 2.0))
            
        except Exception as e:
            logger.error(f"抓取汽车商业评论失败: {e}")
        finally:
            # 关闭 Selenium driver
            if self.driver:
                try:
                    self.driver.quit()
                except:
                    pass
        
        return articles
    
    def _scroll_and_load_page(self) -> str:
        """使用 Selenium 滚动页面并加载动态内容"""
        logger.info(f"启动浏览器进行滚动加载，计划滚动 {self.scroll_times} 次")
        
        try:
            self.driver = create_chrome_driver(headless=True)
            if not self.driver:
                raise RuntimeError("无法创建 Chrome WebDriver")
            
            # 访问页面
            self.driver.get(self.target_url)
            time.sleep(3)  # 等待初始加载
            
            # 滚动页面
            last_height = self.driver.execute_script("return document.body.scrollHeight")
            
            for i in range(self.scroll_times):
                logger.info(f"第 {i+1}/{self.scroll_times} 次滚动")
                
                # 滚动到底部
                self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                
                # 等待新内容加载
                time.sleep(2)
                
                # 计算新的滚动高度
                new_height = self.driver.execute_script("return document.body.scrollHeight")
                
                # 如果高度没有变化，说明已经到底了
                if new_height == last_height:
                    logger.info("已到达页面底部")
                    break
                
                last_height = new_height
            
            # 获取完整页面 HTML
            html_content = self.driver.page_source
            logger.info(f"滚动加载完成，获取到 {len(html_content)} 字符的HTML")
            
            return html_content
            
        except Exception as e:
            logger.error(f"Selenium 滚动加载失败: {e}，将回退到普通请求")
            # 回退到普通请求
            resp = self.session.get(self.target_url, timeout=10)
            resp.encoding = 'UTF-8'
            return resp.text

    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        """获取文章详情内容"""
        try:
            resp = self.session.get(article.url, timeout=10)
            resp.encoding = 'UTF-8'
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # 移除脚本和样式
            for script in soup(["script", "style"]):
                script.decompose()
            
            # 从详情页HTML中提取真实日期
            html_text = resp.text
            date_match = re.search(r'(\d{4}-\d{2}-\d{2})', html_text)
            if date_match:
                article.publish_time = date_match.group(1)
            
            # 查找正文容器 - inabr使用 newsContent 类
            content_div = soup.find('div', class_='newsContent') or \
                          soup.find('div', class_='article-content') or \
                          soup.find('div', class_='content') or \
                          soup.find('article') or \
                          soup.find('div', id='content') or \
                          soup.find('div', class_='post-content')
            
            if content_div:
                article.content = content_div.get_text(separator='\n', strip=True)
                return article
            else:
                # 如果找不到特定容器，尝试获取 body 文本
                article.content = soup.body.get_text(separator='\n', strip=True) if soup.body else ""
                return article
                
        except Exception as e:
            logger.error(f"获取汽车商业评论文章详情失败 {article.url}: {e}")
            return None
