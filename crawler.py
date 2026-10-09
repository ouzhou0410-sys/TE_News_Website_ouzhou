"""
爬虫核心模块
实现中国汽车网新闻爬取逻辑
"""
import logging
from typing import List, Optional
from models import Article
from html_parser import NewsParser
from filters import KeywordFilter
from utils import make_request, random_delay

logger = logging.getLogger(__name__)


class CnAutoNewsCrawler:
    """中国汽车网新闻爬虫"""
    
    def __init__(self, keywords: List[str], max_articles: int = 10, min_date: Optional[str] = None):
        """
        初始化爬虫
        
        Args:
            keywords: 关键词列表
            max_articles: 最大爬取文章数量
            min_date: 最小日期（格式：YYYY-MM-DD），只保留此日期之后的文章
        """
        self.base_url = "http://www.cnautonews.com"
        self.keywords = keywords
        self.max_articles = max_articles
        self.min_date = min_date
        self.parser = NewsParser(self.base_url)
        self.keyword_filter = KeywordFilter(keywords, min_date=min_date)
        
        # 已处理的URL集合，用于去重
        self.processed_urls = set()
        
        # 爬取结果
        self.articles: List[Article] = []
        
        logger.info(f"爬虫初始化完成 - 关键词: {keywords}, 目标数量: {max_articles}, 最小日期: {min_date}")
    
    def crawl(self) -> List[Article]:
        """
        执行爬取任务
        
        Returns:
            爬取到的文章列表
        """
        logger.info("=" * 50)
        logger.info("开始爬取中国汽车网新闻")
        logger.info("=" * 50)
        
        # 策略1: 通过JS索引文件获取数据文件列表
        self._crawl_via_js_index()
        
        logger.info(f"爬取完成！共获取 {len(self.articles)} 篇相关文章")
        return self.articles
    
    def _crawl_via_js_index(self):
        """通过JS索引文件获取新闻数据"""
        logger.info("\n【策略1】通过JS文件获取新闻数据...")
        
        # 定义要爬取的栏目ID列表（从之前的调试中得到）
        category_ids = [
            ('157', '新能源'),  # xinnengyuan
            ('160', '要闻'),    # yaowen
            ('161', '深度'),    # shendu
            ('159', '智能网联'), # zhinengwl
            ('162', '技术与产品'), # chanpin
        ]
        
        for cat_id, cat_name in category_ids:
            if len(self.articles) >= self.max_articles:
                break
            
            logger.info(f"\n处理栏目: {cat_name} (ID: {cat_id})")
            
            # 步骤1: 获取索引JS文件
            index_js_url = f"{self.base_url}/js/{cat_id}/mi4_page_articles_guide.js"
            response = make_request(index_js_url)
            
            if not response:
                logger.warning(f"索引文件请求失败: {index_js_url}")
                continue
            
            # 解析索引文件，获取日期映射
            date_mapping = self.parser.parse_js_index_map(response.text)
            
            if not date_mapping:
                logger.warning(f"未找到日期映射: {cat_id}")
                continue
            
            # 步骤2: 按日期获取新闻数据文件（从最新开始）
            sorted_dates = sorted(date_mapping.keys(), reverse=True)
            
            for date_str in sorted_dates:
                if len(self.articles) >= self.max_articles:
                    break
                
                filename = date_mapping[date_str]
                data_js_url = f"{self.base_url}/js/{cat_id}/{filename}"
                
                logger.debug(f"获取数据文件: {filename}")
                
                response = make_request(data_js_url)
                
                if not response:
                    logger.warning(f"数据文件请求失败: {data_js_url}")
                    continue
                
                # 解析JS文件中的新闻列表
                article_list = self.parser.parse_js_article_list(response.text)
                
                # 处理每篇新闻
                for article_data in article_list:
                    if len(self.articles) >= self.max_articles:
                        break
                    
                    url = article_data['url']
                    
                    # 去重检查
                    if url in self.processed_urls:
                        continue
                    
                    self.processed_urls.add(url)
                    
                    # 创建Article对象
                    article = Article(
                        title=article_data['title'],
                        publish_time=article_data.get('publish_time'),
                        author=article_data.get('author'),
                        content=article_data.get('content'),
                        url=url
                    )
                    
                    # 关键词过滤
                    if self.keyword_filter.is_match(article):
                        self.articles.append(article)
                        matched_keywords = self.keyword_filter.get_matched_keywords(article)
                        logger.info(f"✓ 命中文章 [{matched_keywords}]: {article.title[:50]}")
                    
                    # 随机延时
                    random_delay(0.5, 1.5)
                
                # 每个日期文件之间延时
                random_delay(1.0, 2.0)
            
            # 栏目之间延时
            random_delay(2.0, 3.0)
    
    def _crawl_via_categories(self):
        """通过分类页面获取新闻"""
        logger.info("\n【策略2】遍历分类页面...")
        
        # 常见的分类列表页（根据实际网站结构调整）
        category_list_urls = [
            f"{self.base_url}/yaowen/list_160_1.html",  # 要闻
            f"{self.base_url}/shendu/list_161_1.html",  # 深度
            f"{self.base_url}/xinnengyuan/list_157_1.html",  # 新能源
            f"{self.base_url}/zhinengwl/list_159_1.html", # 智能网联
            f"{self.base_url}/chanpin/list_162_1.html",  # 技术与产品
        ]
        
        for category_url in category_list_urls:
            if len(self.articles) >= self.max_articles:
                break
            
            logger.info(f"\n访问分类列表页: {category_url}")
            
            response = make_request(category_url)
            
            if response:
                article_links = self.parser.parse_category_page(response.text)
                logger.info(f"提取到 {len(article_links)} 条新闻链接")
                
                # 限制每个分类页处理的文章数
                for link_info in article_links[:20]:
                    if len(self.articles) >= self.max_articles:
                        break
                    
                    url = link_info['url']
                    
                    # 去重检查
                    if url in self.processed_urls:
                        continue
                    
                    self.processed_urls.add(url)
                    
                    # 获取并解析文章详情
                    article = self._fetch_and_parse_article(url)
                    
                    if article and self.keyword_filter.is_match(article):
                        self.articles.append(article)
                        matched_keywords = self.keyword_filter.get_matched_keywords(article)
                        logger.info(f"✓ 命中文章 [{matched_keywords}]: {article.title[:50]}")
                    
                    # 随机延时
                    random_delay(1.5, 3.0)
            else:
                logger.warning(f"分类页面访问失败: {category_url}")
            
            # 分类页之间增加延时
            random_delay(2.0, 4.0)
    
    def _fetch_and_parse_article(self, url: str) -> Optional[Article]:
        """
        获取并解析单篇文章
        
        Args:
            url: 文章URL
        
        Returns:
            Article对象，失败返回None
        """
        try:
            response = make_request(url)
            
            if not response:
                logger.warning(f"文章请求失败: {url}")
                return None
            
            article = self.parser.parse_article_detail(response.text, url)
            
            if article:
                logger.debug(f"成功解析: {article.title[:30]}...")
            else:
                logger.warning(f"解析失败: {url}")
            
            return article
            
        except Exception as e:
            logger.error(f"处理文章异常: {url} - {str(e)}")
            return None
    
    def get_results(self) -> List[dict]:
        """
        获取爬取结果（字典格式）
        
        Returns:
            文章字典列表
        """
        return [article.to_dict() for article in self.articles]
