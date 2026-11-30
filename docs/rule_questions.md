# Known side-check limitation

This note describes the S05 side-check diagnostic. It does not change any strategy, cost, signal or score.

## 已知旁证限制
1. 【FINAL-NEW-01；未修；仅旁证】S05的95%旁证若长断档后首个合格H4桶缺开头分钟，核心仍按名义桶起点消费reset：首恢复部分桶没有重置，下一桶才重置。假行情旧段240分钟、断档超过72小时、恢复01:01起239分钟，再接完整240分钟；应为[False, True, False]，实际[False, False, True]。默认完整桶路径为[False, True]，不受此例影响。相关修复仅限S17日线。旁证不计分；真实触发次数另量化。
