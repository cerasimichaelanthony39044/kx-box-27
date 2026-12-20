// 自检：没有秤的时候，用核心 0 假扮“显示板 + 5 个秤”，检查旁听的代码对不对。
//
// ⚠ 自检会让 DT、SCK 引脚输出信号。接了秤或显示板时绝对不能用！
// 平时不会编译进去，只有用 platformio.ini 里的 self_test 环境才会启用。
//
// 用法：电脑发来任意一个字符后开始，每种时钟速度输出一行结果。
// 测完以后改成模拟正常工作：5 个通道每秒约 10 个读数，通道 n 的读数是 n*10000 到 n*10000+9。
#pragma once

enum Fault { NO_FAULT, EXTRA_PULSE, MISSING_PULSE, DT_STUCK_HIGH, DT_STUCK_LOW, FAULT_COUNT };

struct FakeScale {
  int step;                 // 0 准备发送，1–50 正在发送，之后检查结果
  int32_t value;            // 这次发送的读数
  int fault;                // 这次故意制造的故障
  uint32_t next;            // 下一步的时间
  uint32_t okBefore;        // 发送前旁听成功的次数
};

struct TestResult {
  uint32_t sent, ok, missed, wrong;   // 正常的读数：发送、正确、漏掉、读错
  uint32_t faults, accepted;          // 有故障的读数：发送、没被识破
};

FakeScale fakes[CHANNELS];

void setPin(uint32_t bit, bool high) {
  REG_WRITE(high ? GPIO_OUT_W1TS_REG : GPIO_OUT_W1TC_REG, bit);
}

// 让一个假秤走一步。halfTicks 是时钟高电平（也是低电平）的长度，us 是每微秒的周期数。
void fakeStep(int ch, uint32_t halfTicks, uint32_t us, bool withFaults, TestResult &result) {
  FakeScale &f = fakes[ch];
  Listener &s = listeners[ch];
  int pulses = PULSES_PER_FRAME + (f.fault == EXTRA_PULSE) - (f.fault == MISSING_PULSE);

  if (f.step == 0) {                      // DT 变低：有新读数了
    f.value = (int32_t)(random(1, 0xFFFFFF) << 8) >> 8;
    if (f.value == 0x7FFFFF || f.value == -0x800000) f.value = 0;
    f.okBefore = s.okCount;
    setPin(s.dtBit, f.fault == DT_STUCK_HIGH);
    f.step = 1;
    f.next = ESP.getCycleCount() + 20 * us;

  } else if (f.step <= pulses * 2) {      // 单数步 SCK 变高并送出一位，双数步 SCK 变低
    if (f.step % 2 == 1) {
      int pulse = (f.step + 1) / 2;
      bool bit = pulse <= 24 ? (f.value >> (24 - pulse)) & 1 : true;
      if (f.fault == DT_STUCK_HIGH) bit = true;
      if (f.fault == DT_STUCK_LOW) bit = false;
      setPin(s.sckBit, true);
      setPin(s.dtBit, bit);
    } else {
      setPin(s.sckBit, false);
    }
    f.step++;
    bool sentAll = f.step > pulses * 2;
    f.next = ESP.getCycleCount() + (sentAll ? 1500 * us : halfTicks);

  } else {                                // 对答案
    bool received = s.okCount != f.okBefore;
    if (f.fault == NO_FAULT) {
      result.sent++;
      if (!received) result.missed++;
      else if (s.value == f.value) result.ok++;
      else result.wrong++;
    } else {
      result.faults++;
      if (received) result.accepted++;
    }
    setPin(s.dtBit, true);
    f.fault = withFaults ? (int)random(FAULT_COUNT) : (int)NO_FAULT;
    f.step = 0;
    f.next = ESP.getCycleCount() + random(500, 5000) * us;   // 间隔随机，各通道经常撞在一起
  }
}

void runTest(float halfUs, int channels, bool withFaults) {
  const uint32_t us = ESP.getCpuFreqMHz();
  TestResult result = {};
  for (int i = 0; i < CHANNELS; i++) {
    fakes[i] = {};
    fakes[i].next = ESP.getCycleCount();
  }
  uint32_t start = millis();
  while (millis() - start < 3000) {
    for (int i = 0; i < channels; i++) {
      if ((int32_t)(ESP.getCycleCount() - fakes[i].next) >= 0) {
        fakeStep(i, halfUs * us, us, withFaults, result);
      }
    }
  }
  for (int i = 0; i < CHANNELS; i++) {    // 传到一半的也停下来，恢复成安静状态
    setPin(listeners[i].sckBit, false);
    setPin(listeners[i].dtBit, true);
  }
  Serial.printf("{\"test\": {\"half_us\": %.1f, \"channels\": %d, \"sent\": %lu, \"ok\": %lu, \"missed\": %lu, "
                "\"wrong\": %lu, \"faults\": %lu, \"accepted\": %lu}}\r\n",
                halfUs, channels, result.sent, result.ok, result.missed, result.wrong,
                result.faults, result.accepted);
  vTaskDelay(pdMS_TO_TICKS(50));
}

void selfTestTask(void *) {
  Serial.begin(115200);
  while (!Serial.available()) vTaskDelay(pdMS_TO_TICKS(10));

  const float speeds[] = {50, 20, 10, 5, 2, 1, 0.5};
  for (float halfUs : speeds) {
    runTest(halfUs, 1, false);
    runTest(halfUs, CHANNELS, false);
  }
  runTest(5, CHANNELS, true);
  Serial.println("{\"test\": \"done\"}");

  // 模拟正常工作：连同发送给电脑的部分一起检查
  xTaskCreatePinnedToCore(sendTask, "send", 4096, nullptr, 2, nullptr, 0);
  const uint32_t us = ESP.getCpuFreqMHz();
  TestResult unused = {};
  for (int round = 0; ; round++) {
    for (int i = 0; i < CHANNELS; i++) {
      fakes[i] = {};
      do {
        fakeStep(i, 5 * us, us, false, unused);
        if (fakes[i].step == 1) fakes[i].value = i * 10000 + round % 10;
        delayMicroseconds(5);
      } while (fakes[i].step <= PULSES_PER_FRAME * 2);
    }
    vTaskDelay(pdMS_TO_TICKS(98));
  }
}
