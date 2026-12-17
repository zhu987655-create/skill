"""嵌入式源码的中英文检索词。索引保留原名，查询时才展开同义词。"""

import re
import unicodedata


# 每行一个概念。中文短语按最长优先匹配，英文首项是中文的索引词。
_CONCEPTS = {
    "温度 温感": "temperature temp temperatures",
    "补偿": "compensate compensation compensated compensating",
    "湿度": "humidity humid hum",
    "气压 压力": "pressure press",
    "校准 标定": "calibrate calibration calib",
    "传感器": "sensor sensors",
    "超时": "timeout timedout timeouts timeoutms",
    "初始化 初始配置": "init initialize initialise initialization setup",
    "反初始化 去初始化": "deinit deinitialize teardown",
    "发送 传送 发射": "transmit tx send write transmitting",
    "接收 收取": "receive rx recv read receiving",
    "读取 读出": "read get rx receive",
    "写入 写出": "write set tx transmit",
    "复位 重置": "reset rst resets resetting",
    "总线": "bus buses",
    "采样 取样": "sample sampling samples sampled",
    "时钟": "clock clk clocks",
    "频率": "frequency freq hz",
    "延时 延迟": "delay sleep wait",
    "定时器": "timer tim timers",
    "看门狗": "watchdog wdt iwdg",
    "实时时钟": "rtc",
    "任务": "task tasks",
    "调度 调度器": "scheduler schedule scheduling",
    "线程": "thread threads",
    "信号量": "semaphore sem",
    "互斥锁 互斥量": "mutex",
    "内存池": "mempool",
    "内存": "memory mem",
    "分配": "allocate alloc malloc",
    "释放": "release free",
    "发布": "publish",
    "订阅": "subscribe",
    "保持寄存器": "holding",
    "电机 马达": "motor motors",
    "速度 转速": "speed rpm",
    "电池": "battery bat",
    "电压": "voltage volt",
    "加速度计 加速度": "acceleration accelerometer accel",
    "陀螺仪": "gyroscope gyro",
    "字体": "font fonts",
    "绘制 绘图": "draw",
    "矩形 方框": "box rect rectangle",
    "标签": "label",
    "文本 文字": "text string str",
    "图表": "chart",
    "滑块": "slider",
    "音频": "audio",
    "卷积": "convolution convolve conv",
    "池化": "pool pooling maxpool avgpool",
    "滤波 滤波器": "filter filtering",
    "均方根": "rms",
    "测量": "measure measurement",
    "仲裁器": "arbiter",
    "分页": "page",
    "启动 开始": "start begin",
    "停止": "stop halt",
    "创建": "create new",
    "删除": "delete remove",
    "文件": "file",
    "文件系统": "filesystem",
    "目录": "dir directory",
    "擦除": "erase",
    "闪存": "flash",
    "磁力计 指南针": "compass magnetometer",
    "中断": "interrupt irq irqn isr interrupts intr",
    "回调": "callback cb callbacks",
    "状态机 有限状态机": "fsm statemachine state",
    "缓冲区 缓冲": "buffer buf buffers",
    "队列": "queue queues",
    "先进先出": "fifo",
    "环形缓冲区 环形缓冲": "ring ringbuffer circular",
    "串口 串行口": "uart usart serial",
    "两线总线": "i2c twi",
    "串行外设接口": "spi",
    "直接内存访问 直接存储器访问": "dma",
    "通用输入输出": "gpio",
    "引脚 管脚": "pin pins gpio",
    "输入": "input in",
    "输出": "output out",
    "脉宽调制 脉冲宽度调制": "pwm",
    "占空比": "duty dutycycle",
    "比例积分微分": "pid",
    "模数转换": "adc",
    "数模转换": "dac",
    "寄存器": "register reg regs",
    "设备地址 从机地址 地址": "address addr",
    "主机 主模式": "master controller",
    "从机 从模式": "slave target",
    "使能 启用": "enable enabled",
    "禁用 关闭": "disable disabled",
    "错误 异常 故障": "error err fault failure",
    "重试": "retry retries",
    "恢复": "recover recovery",
    "应答": "ack acknowledge",
    "无应答 非应答": "nack noack",
    "校验和": "checksum",
    "循环冗余校验": "crc",
    "按键": "button key keys",
    "消抖 去抖 防抖": "debounce debouncing",
    "显示屏 屏幕 显示": "display lcd panel screen",
    "硬件描述语言 寄存器传输级 硬件逻辑": "rtl verilog systemverilog sv hdl",
}
_FILLER = (
    "请问 请 帮我 我想 想要 如何 怎么 怎样 实现 处理 执行 进行 通过 使用 设置 一个 一下 "
    "查找 搜索 查 看 找 查询 关于 相关 示例 代码 片段 函数 接口 驱动 硬件 芯片 数据 过程 "
    "问题 方法 程序 源码 文件 模块 发生 方式 时间 的 时 后 前 和 与 或 了 在 下 中 用"
)
_EN_STOP = set("and or not near the in of to for how a an with code example function".split())
_ALIASES = {}
_CHINESE = dict.fromkeys(_FILLER.split(), "")
for _phrases, _terms in _CONCEPTS.items():
    _group = _terms.split()
    for _word in _group:
        # 一词多义时优先精确含义，如 write 对应“写入”，也可以匹配“发送”。
        if _word == _group[0] or _word not in _ALIASES:
            _ALIASES[_word] = _group
    for _word in _phrases.split():
        _CHINESE[_word] = _group[0]

_PHRASE = re.compile("|".join(sorted(_CHINESE, key=len, reverse=True)))
_RUN = re.compile(r"[a-zA-Z0-9]+(?:_+[a-zA-Z0-9]+)*|[\u3400-\u9fff]+")
_BOUNDARY = re.compile(r"_+|(?<=[a-z])(?=[A-Z])|(?<=[A-Z0-9])(?=[A-Z][a-z])")
_INSTANCE = re.compile(r"(i2c|spi|uart|usart|adc|dac|tim|dma|pwm)\d+|"
                       r"(gpio)[a-z]|(stm32|esp32|gd32|nrf52)[a-z0-9]+")
_MAX_GROUPS = 12
_MAX_TOKEN = 96


def _chinese_terms(run):
    start = 0
    for match in _PHRASE.finditer(run):
        for i in range(start, match.start() - 1):
            yield run[i:i + 2]
        primary = _CHINESE[match[0]]
        if primary:
            yield primary
        start = match.end()
    for i in range(start, len(run) - 1):
        yield run[i:i + 2]


def _identifiers(text):
    for run in _RUN.findall(unicodedata.normalize("NFKC", text)):
        if not run.isascii():
            for term in _chinese_terms(run):
                yield term, [term]
            continue
        compact = run.lower().replace("_", "")
        # CMSIS 将中断号写作 IRQn，不拆成 IR 与 Qn。
        parts = [part.lower() for part in _BOUNDARY.split(run.replace("IRQn", "IRQN"))
                 if 1 < len(part) <= _MAX_TOKEN and not part.isdigit()]
        if compact and len(compact) <= _MAX_TOKEN and not compact.isdigit():
            yield compact, parts
        elif parts:
            yield "", parts


def index_terms(text: str) -> str:
    """完整标识符和组成词均可匹配，保留词频，避免向索引重复灌入同义词。"""
    # 仅凭 C 注释中的 module 一词不能把驱动归为硬件逻辑。
    terms = ["rtl"] if re.match(r"\s*module\s+[A-Za-z_$]\w*", text) else []
    for compact, parts in _identifiers(text):
        if compact and compact not in parts and len(compact) > 1:
            terms.append(compact)
        for part in parts:
            terms.append(part)
            instance = _INSTANCE.fullmatch(part)
            if instance:
                terms.append(instance[instance.lastindex])
    return " ".join(terms)


def query_groups(text: str) -> list[list[str]]:
    """每组同义词可用 OR 查询。调用端仍应逐词加引号，整条 MATCH 参数绑定。"""
    groups, seen = [], set()
    for compact, parts in _identifiers(text[:1024]):
        if compact in _ALIASES:
            parts = [compact]
        for part in parts:
            if part in _EN_STOP:
                continue
            aliases = _ALIASES.get(part, [part])
            if aliases[0] in seen:
                continue
            seen.add(aliases[0])
            group = list(aliases)
            if compact and compact != part and compact not in group:
                group.append(compact)
            groups.append(group)
            if len(groups) == _MAX_GROUPS:
                return groups
    return groups
