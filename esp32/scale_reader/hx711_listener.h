// 旁听 HX711：只看信号，从不输出信号（方案 A）
//
// HX711 的规则：
//   1. DT 变低，表示有新读数可以取。
//   2. 显示板让 SCK 变高、变低 25 次。前 24 次每次送出一位数据，高位在前。
//   3. 第 25 次之后 DT 变回高，等下一个读数。
// 每一位数据都等到 SCK 下一次变高之前才取，这时 DT 最稳。
// 在 SCK 变低的那一刻取不行：DT 还没稳，1 有时会读成 0（2026-12-20 实测）。
#pragma once
#include <stdint.h>

const int PULSES_PER_FRAME = 25;

struct Listener {
  uint32_t dtBit;               // DT 引脚在寄存器里的位置
  uint32_t sckBit;              // SCK 引脚在寄存器里的位置

  uint32_t bits;                // 正在接收的数据
  int pulses;                   // 已经数到第几个时钟
  bool good;                    // 到目前为止有没有发现异常
  uint32_t lastEdge;            // SCK 最近一次变化的时间

  // 下面几个由另一个核心读取，所以加 volatile
  volatile int32_t value;       // 最近一个正确的读数
  volatile uint32_t okCount;    // 成功次数，变了就说明有新读数
  volatile uint32_t badCount;   // 失败次数
};

// SCK 变化时调用。before 是变化前各引脚的状态，pins 是变化后的状态。
static inline __attribute__((always_inline))
void onClockChange(Listener &s, uint32_t before, uint32_t pins, uint32_t now) {
  s.lastEdge = now;

  if (pins & s.sckBit) {                  // SCK 变高
    if (s.pulses == 0) {
      s.bits = 0;
      s.good = !(before & s.dtBit);       // 开始前 DT 必须是低，否则可能 DT 没接好
    } else {
      s.bits = (s.bits << 1) | ((before & s.dtBit) ? 1 : 0);   // 取上一次时钟送出的那一位
    }
    s.pulses++;
  }
}

// SCK 停了一会儿，说明一个读数传完了。有任何异常就整个丢掉，不猜。
static inline __attribute__((always_inline))
void finishFrame(Listener &s, uint32_t pins) {
  int32_t value = (int32_t)(s.bits << 8) >> 8;            // 24 位有符号数转成 32 位
  bool outOfRange = value == 0x7FFFFF || value == -0x800000;  // 超出量程或传感器没接好

  bool dtHigh = pins & s.dtBit;                               // 第 25 次之后 DT 应该变回高

  if (s.good && dtHigh && s.pulses == PULSES_PER_FRAME && !outOfRange) {
    s.value = value;
    s.okCount = s.okCount + 1;
  } else {
    s.badCount = s.badCount + 1;
  }
  s.pulses = 0;
}
