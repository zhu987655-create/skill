"""中英文检索词测试，不依赖特定数据库。"""

import unittest

from corpus_terms import index_terms, query_groups


class CorpusTermsTests(unittest.TestCase):
    def assertMatch(self, query, text):
        tokens = set(index_terms(text).split())
        groups = query_groups(query)
        self.assertTrue(groups)
        for group in groups:
            self.assertFalse(tokens.isdisjoint(group), (query, group, tokens))

    def test_api_tokens(self):
        api = "HAL_I2C_Master_Transmit_DMA"
        terms = index_terms(api).split()
        self.assertEqual(terms, ["hali2cmastertransmitdma", "hal", "i2c", "master", "transmit", "dma"])
        self.assertMatch(api, "Hal_I2c_Master_Transmit_Dma")
        self.assertMatch("STM32 I²C 发送 DMA", "stm32f4xx " + api)
        self.assertMatch("BME280温度补偿", "BME280CompensateTemperature")
        self.assertMatch("ＳＴ７７８９ 初始化", "st7789_init")
        self.assertMatch("串口中断", "USART1_IRQn")

    def test_intent_groups(self):
        self.assertEqual(len(query_groups("温度补偿")), 2)
        self.assertMatch("温度补偿", "compensated_temp")
        self.assertMatch("temp compensation", "采集温度补偿结果")
        self.assertMatch("帮我查一下总线超时后怎么复位", "busTimeoutReset")
        self.assertMatch("SPI 读取寄存器", "spi2_read_reg")
        self.assertMatch("GPIO 输出", "GPIOA_Output")
        self.assertMatch("时钟采样", "sample_clk")
        self.assertMatch("PWM PID", "pwm_pid")
        self.assertMatch("状态机 UART FIFO 硬件 RTL", "module uart_fifo_fsm")
        self.assertNotIn("rtl", index_terms("/* UART module */ void uart_rx(void) {}").split())
        self.assertMatch("文件读取", "lfs_file_read")
        self.assertMatch("RT-Thread 定时器启动", "rt_thread rt_timer_start")
        self.assertMatch("信号量释放", "rt_sem_release")
        self.assertMatch("MQTT 发布", "MQTT_Publish")
        self.assertMatch("电机转速", "Motors::setSpeed")
        self.assertMatch("图表创建", "lv_chart_create")
        self.assertMatch("加速度", "raw_acceleration_get")
        self.assertMatch("脉宽调制", "timer_pwm")
        self.assertMatch("瓷片电容", "贴片瓷片电容器")

    def test_control_characters_and_caps(self):
        self.assertEqual(query_groups("请问一下 AND or NOT NEAR * % _ \0"), [])
        self.assertEqual(query_groups("UART 串口 uart"), [query_groups("UART")[0]])
        query = '":" OR (temp* NOT [timeout]) NEAR DROP TABLE -- ' + " 词组".join(
            "chip" + str(i) for i in range(1000))
        groups = query_groups(query)
        self.assertLessEqual(len(groups), 12)
        self.assertIn("timeout", {w for g in groups for w in g})
        for group in groups:
            self.assertTrue(all(w.isalnum() and w == w.lower() and len(w) <= 96 for w in group))
        self.assertTrue(all(w.isalnum() for w in index_terms(query).split()))
        self.assertEqual(query_groups("z" * 1200), [])


if __name__ == "__main__":
    unittest.main()
