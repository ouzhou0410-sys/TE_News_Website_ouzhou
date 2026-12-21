import unittest

from adapters.retail_adapter import RetailAdapter


class RetailTextTests(unittest.TestCase):
    def setUp(self):
        self.adapter = RetailAdapter(min_date='2026-11-25')

    def test_november_25_period_separated(self):
        text = ('乘用车：11月1-22日，全国乘用车市场零售98.4万辆，同比去年11月同期下降25%，'
                '环比下降1%，今年以来累计零售1,596.2万辆，同比下降22%。'
                '11月1-22日,全国乘用车厂商批发126.0万辆，同比去年11月同期下降21%，'
                '环比增长9%，今年以来累计批发2,363万辆，同比下降7%。')
        result = self.adapter._process_pv_text(text)
        self.assertEqual(result.count('\n'), 1)
        for value in ['98.4', '1,596.2', '126.0', '2,363']:
            self.assertIn('[[p:' + value + '万辆]]', result)
        self.assertIn('[[d:下降25%]]', result)
        self.assertIn('[[u:环比增长9%]]', result)
        self.assertNotIn('。。', result)

    def test_single_sentence_also_marked(self):
        result = self.adapter._process_pv_text('乘用车：零售53.4万辆，较上月同期增长7%。')
        self.assertIn('[[p:53.4万辆]]', result)
        self.assertIn('[[u:环比增长7%]]', result)

    def test_all_clauses_preserved(self):
        for separator in ['；', ';', '。']:
            with self.subTest(separator=separator):
                result = self.adapter._process_pv_text(separator.join(
                    ['零售53.4万辆', '批发80万辆', '累计2363万辆']) + '。')
                self.assertEqual(result.count('[[p:'), 3)
                self.assertIn('[[p:2363万辆]]', result)

    def test_empty(self):
        self.assertEqual(self.adapter._process_pv_text(''), '')


if __name__ == '__main__':
    unittest.main()
