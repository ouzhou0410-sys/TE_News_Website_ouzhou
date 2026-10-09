"""
商品价格数据适配器
抓取黄金、铜、银、铝、原油等大宗商品价格数据
特点：不需要AI总结，直接推送数据库
"""
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from workflow_utils.logger import logger


class CommoditiesAdapter:
    """商品价格数据适配器（独立实现，不继承 BaseSiteAdapter）
    
    抓取数据源：
    1. 黄金：上海黄金交易所 (sge.com.cn)
    2. 铜、银、铝、石油：生意社 (sunsirs.com)
    """
    
    def __init__(self, keywords: List[str] = None, max_articles: int = 100, 
                 min_date: str = None, date_mode: str = "yesterday"):
        # 商品数据不需要关键词筛选
        self.keywords = keywords or []
        self.max_articles = max_articles
        self.min_date = min_date
        self.date_mode = date_mode
        self.site_name = "commodities"
        self.timeout = 30
        
    def crawl(self) -> List[Dict]:
        """
        抓取昨天的商品价格数据
        
        Returns:
            商品价格数据列表
        """
        # 计算昨天的日期
        if self.min_date:
            yesterday_str = self.min_date
        else:
            yesterday = datetime.now() - timedelta(days=1)
            yesterday_str = yesterday.strftime("%Y-%m-%d")
        
        logger.info(f"开始抓取商品价格数据，日期: {yesterday_str}")
        
        try:
            # 抓取各种商品价格
            gold_price = self._get_gold_price(yesterday_str)
            copper_price = self._get_sunsirs_price("铜", "https://www.sunsirs.com/uk/prodetail-524.html", yesterday_str)
            silver_price = self._get_sunsirs_price("银", "https://www.sunsirs.com/uk/prodetail-544.html", yesterday_str)
            aluminum_price = self._get_sunsirs_price("铝", "https://www.sunsirs.com/uk/prodetail-482.html", yesterday_str)
            crude_oil_price = self._get_sunsirs_price("原油", "https://www.sunsirs.com/uk/prodetail-1036.html", yesterday_str)
            
            # 检查是否所有数据都获取成功
            if all(p is not None for p in [gold_price, copper_price, silver_price, aluminum_price, crude_oil_price]):
                result = [{
                    "日期": yesterday_str,
                    "铜": copper_price,
                    "金": gold_price,
                    "银": silver_price,
                    "铝": aluminum_price,
                    "原油": crude_oil_price,
                    "source": "commodities"  # 添加来源标识，用于主程序筛选
                }]
                logger.info(f"成功抓取商品价格数据: {result}")
                return result
            else:
                failed_items = []
                if gold_price is None: failed_items.append("金")
                if copper_price is None: failed_items.append("铜")
                if silver_price is None: failed_items.append("银")
                if aluminum_price is None: failed_items.append("铝")
                if crude_oil_price is None: failed_items.append("原油")
                logger.error(f"部分商品价格数据获取失败: {', '.join(failed_items)}")
                return []
                
        except Exception as e:
            logger.error(f"抓取商品价格数据失败: {e}", exc_info=True)
            return []
    
    def run(self) -> List[Dict]:
        """
        执行完整的爬取流程（兼容 BaseSiteAdapter 接口）
        
        Returns:
            商品价格数据列表
        """
        logger.info(f"开始爬取站点: {self.site_name}")
        results = self.crawl()
        logger.info(f"站点 {self.site_name} 爬取完成，共获取 {len(results)} 条数据")
        return results
    
    def _get_gold_price(self, date_str: str) -> Optional[float]:
        """
        从上海黄金交易所获取金价
        
        Args:
            date_str: 日期字符串 (YYYY-MM-DD)
            
        Returns:
            黄金收盘价格，失败返回 None
        """
        try:
            url = f"https://www.sge.com.cn/sjzx/quotation_daily_new?start_date={date_str}&end_date={date_str}&inst_ids=Au99.95"
            logger.info(f"抓取黄金价格: {url}")
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            }
            
            response = requests.get(url, headers=headers, timeout=self.timeout)
            response.encoding = 'utf-8'
            
            if response.status_code != 200:
                logger.error(f"黄金价格页面请求失败: {response.status_code}")
                return None
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 查找表格 - 尝试多种选择器
            table = soup.find('table', class_='daily_new_table')
            if not table:
                logger.warning("未找到class='daily_new_table'的表格，尝试其他方式...")
                # 尝试查找所有表格
                all_tables = soup.find_all('table')
                if not all_tables:
                    logger.error("页面中没有任何表格")
                    return None
                # 使用第一个表格
                table = all_tables[0]
                logger.info(f"使用页面中的第一个表格")
            
            # 直接查找 tbody 中的所有 tr
            tbody = table.find('tbody')
            rows = []
            if tbody:
                rows = tbody.find_all('tr')
            else:
                # 如果没有tbody，直接在table中查找tr
                logger.warning("未找到tbody，直接在table中查找行")
                rows = table.find_all('tr')
            
            if not rows:
                logger.error("黄金价格表格中没有数据行")
                logger.debug(f"表格HTML: {str(table)[:500]}")
                return None
            
            # 解析第一行数据
            first_row = rows[0]
            cells = first_row.find_all('td')
            
            if len(cells) < 6:
                logger.error(f"黄金价格表格列数不足: {len(cells)}，期望至少6列")
                logger.debug(f"单元格内容: {[cell.get_text().strip() for cell in cells]}")
                return None
            
            # 根据HTML结构，收盘价在第6个td (索引5)
            # 表头顺序: 日期(1) | 合约(2) | 开盘价(3) | 最高价(4) | 最低价(5) | 收盘价(6) | ...
            # 数据行: 2026-06-05 | Au99.95 | 972.00 | 972.00 | 971.00 | 971.66 | ...
            closing_price_text = cells[5].get_text().strip()
            
            try:
                closing_price = float(closing_price_text)
                logger.info(f"获取到黄金价格: {closing_price} (原始文本: '{closing_price_text}')")
                return closing_price
            except ValueError as e:
                logger.error(f"收盘价格式转换失败: '{closing_price_text}', 错误: {e}")
                return None
                
        except Exception as e:
            logger.error(f"获取黄金价格失败: {e}", exc_info=True)
            return None
    
    def _get_sunsirs_price(self, commodity_name: str, url: str, target_date: str) -> Optional[float]:
        """
        从生意社获取商品价格
        
        Args:
            commodity_name: 商品名称（用于日志）
            url: 商品详情页URL
            target_date: 目标日期 (YYYY-MM-DD)
            
        Returns:
            商品价格，失败返回 None
        """
        try:
            logger.info(f"抓取{commodity_name}价格: {url}")
            
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            }
            
            response = requests.get(url, headers=headers, timeout=self.timeout)
            response.encoding = 'utf-8'
            
            if response.status_code != 200:
                logger.error(f"{commodity_name}价格页面请求失败: {response.status_code}")
                return None
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 查找表格
            tables = soup.find_all('table')
            if not tables:
                logger.error(f"未找到{commodity_name}价格表格")
                return None
            
            # 遍历所有表格，查找包含目标日期的行
            target_price = None
            for table in tables:
                rows = table.find_all('tr')
                for row in rows:
                    cells = row.find_all('td')
                    if len(cells) >= 4:
                        # 根据HTML结构: Commodity | Sectors | Price | Date
                        date_cell = cells[3].get_text().strip()
                        if target_date in date_cell:
                            # 找到目标日期的行，提取价格（第3个td，索引2）
                            price_text = cells[2].get_text().strip()
                            # 移除逗号等分隔符
                            price_text = price_text.replace(',', '')
                            target_price = float(price_text)
                            logger.info(f"获取到{commodity_name}价格: {target_price} (日期: {date_cell})")
                            break
                
                if target_price is not None:
                    break
            
            if target_price is None:
                logger.warning(f"未找到{commodity_name}在{target_date}的价格数据")
            
            return target_price
                
        except Exception as e:
            logger.error(f"获取{commodity_name}价格失败: {e}", exc_info=True)
            return None
