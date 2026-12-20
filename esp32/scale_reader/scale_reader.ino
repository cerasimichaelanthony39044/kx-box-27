// ESP32-S3：旁听 5 个秤的读数，通过 USB 发给电脑（方案 A）
//
// 每秒约 10 行，例如：{"t": 12345, "raw": [81234, 79881, 102933, 99120, null]}
// 没有新读数的通道为 null。这里不做校准和计算，都由电脑完成。
//
// 两个核心分工：核心 1 专心看信号，核心 0 负责发给电脑，互不耽误。
//
// Arduino IDE 的设置（“工具”菜单）：
//   开发板：ESP32S3 Dev Module
//   USB CDC On Boot：Enabled
//   Flash Size：16MB

#include "soc/gpio_reg.h"
#include "hx711_listener.h"

#if !ARDUINO_USB_CDC_ON_BOOT
#error "请在“工具”菜单里把 USB CDC On Boot 设为 Enabled，否则电脑收不到数据"
#endif

const int CHANNELS = 5;
//                              盐  鸡精 生抽 蚝油  油
const int DT_PINS[CHANNELS]  = {15,   6,   4,  17,  9 };
const int SCK_PINS[CHANNELS] = {16,   7,   5,  18, 10 };
// 引脚编号必须小于 32，因为下面是一次读取 0–31 号引脚

const uint32_t SEND_EVERY_MS = 100;       // 每隔多久发一行读数
const uint32_t INFO_EVERY_MS = 5000;      // 每隔多久发一行统计，方便查问题
const uint32_t FRAME_END_US = 1000;       // SCK 停了这么久，算一个读数传完
const uint32_t LISTEN_US = 50000;         // 每轮连续旁听多久
const uint32_t LISTEN_MAX_US = 100000;    // 一轮最长多久，防止一直出不来

Listener listeners[CHANNELS];

// ---------- 核心 1：看信号 ----------

// 连续旁听一轮。期间关掉本核心的中断，否则时钟太快时会漏看。
// IRAM_ATTR 让它在内存里运行，速度稳定。编译时关于它的警告（-Wattributes）不用管。
void IRAM_ATTR listenOnce() {
  const uint32_t ticksPerUs = ESP.getCpuFreqMHz();
  static uint32_t before = REG_READ(GPIO_IN_REG);
  static uint32_t allClocks = 0;
  if (allClocks == 0) {
    for (int i = 0; i < CHANNELS; i++) allClocks |= listeners[i].sckBit;
  }

  noInterrupts();
  uint32_t start = ESP.getCycleCount();
  int check = 0;                          // 轮流检查哪个通道传完了
  while (true) {
    uint32_t pins = REG_READ(GPIO_IN_REG);
    uint32_t now = ESP.getCycleCount();
    uint32_t changed = (pins ^ before) & allClocks;
    if (changed) {
      for (int i = 0; i < CHANNELS; i++) {
        if (changed & listeners[i].sckBit) onClockChange(listeners[i], before, pins, now);
      }
    }
    before = pins;

    // 每次只检查一个通道，让循环尽量快
    Listener &s = listeners[check];
    if (s.pulses > 0 && now - s.lastEdge > FRAME_END_US * ticksPerUs) finishFrame(s, pins);
    if (++check < CHANNELS) continue;
    check = 0;

    // 时间到了，并且没有传到一半的读数，就结束这一轮
    uint32_t used = now - start;
    if (used < LISTEN_US * ticksPerUs) continue;
    bool busy = false;
    for (int i = 0; i < CHANNELS; i++) busy |= listeners[i].pulses > 0;
    if (!busy || used > LISTEN_MAX_US * ticksPerUs) break;
  }
  interrupts();
}

// ---------- 核心 0：发给电脑 ----------

void sendReadings() {
  static uint32_t sentCount[CHANNELS];    // 上次发送时的成功次数
  String line = "{\"t\": " + String(millis()) + ", \"raw\": [";
  for (int i = 0; i < CHANNELS; i++) {
    uint32_t count = listeners[i].okCount;
    if (i > 0) line += ", ";
    line += (count != sentCount[i]) ? String(listeners[i].value) : String("null");
    sentCount[i] = count;
  }
  Serial.println(line + "]}");
}

void sendInfo() {
  String ok, bad;
  for (int i = 0; i < CHANNELS; i++) {
    String comma = i > 0 ? ", " : "";
    ok += comma + String(listeners[i].okCount);
    bad += comma + String(listeners[i].badCount);
  }
  Serial.println("{\"info\": {\"ok\": [" + ok + "], \"bad\": [" + bad + "]}}");
}

void sendTask(void *) {
  Serial.begin(115200);
  Serial.setTxTimeoutMs(0);               // 电脑没在接收时直接丢掉，不要卡住

  uint32_t lastInfo = 0;
  TickType_t wakeTime = xTaskGetTickCount();
  while (true) {
    vTaskDelayUntil(&wakeTime, pdMS_TO_TICKS(SEND_EVERY_MS));
    sendReadings();
    if (millis() - lastInfo >= INFO_EVERY_MS) {
      lastInfo = millis();
      sendInfo();
    }
  }
}

// ---------- 启动 ----------

#ifdef SELF_TEST
#include "self_test.h"
#endif

void setup() {
  for (int i = 0; i < CHANNELS; i++) {
    // 全部是输入，绝不输出。上拉和下拉很弱，只是让没接秤的引脚保持安静。
    pinMode(DT_PINS[i], INPUT_PULLUP);
    pinMode(SCK_PINS[i], INPUT_PULLDOWN);
    listeners[i].dtBit = 1UL << DT_PINS[i];
    listeners[i].sckBit = 1UL << SCK_PINS[i];
  }

#ifdef SELF_TEST
  for (int i = 0; i < CHANNELS; i++) {
    digitalWrite(DT_PINS[i], HIGH);
    digitalWrite(SCK_PINS[i], LOW);
    pinMode(DT_PINS[i], OUTPUT);
    pinMode(SCK_PINS[i], OUTPUT);
  }
  xTaskCreatePinnedToCore(selfTestTask, "test", 8192, nullptr, 1, nullptr, 0);
#else
  xTaskCreatePinnedToCore(sendTask, "send", 4096, nullptr, 1, nullptr, 0);
#endif
}

void loop() {                             // loop 固定在核心 1 运行
  listenOnce();
}
