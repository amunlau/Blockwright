# 采集板的供电、故障联锁与跨域上传

## 采集板上电、故障联锁与样本上传

电源、配置与采样时钟都就绪后，一笔样本怎样走到主机？失锁时谁会阻止继续采集？

1. J1 的输入经 U1 保护后分成两支。U3 常开支路先供给自带振荡器的 U8，U8 即使关闭全部受控电源也能保留故障记录。
   j1.vin → fuse.in / fuse.out → pmic.vin / fuse.out → aon.vin / aon.vout → seq.vcc
2. U8 按核心、数字 I/O、模拟三路的次序拉高 EN。每一步都等待对应 PG 合格。图上端的负载引脚组标出了每条电源网负责的部件。
   seq.en → pmic.en / pmic.pg → seq.pg / pmic.vcore → pcore.vcc / pmic.vio → pio.vdd / pmic.vana → pana.avdd
3. 采样时钟源 U4 输出时钟并返回锁定状态。U6 的配置逻辑可独立启动。U8 在三个 PG、锁定和配置完成均成立后释放 ADC 复位。U5 自治初始化完成后返回 READY，U8 才允许接收器采集。
   pll.lock → seq.lock / cfg.done → seq.done / seq.adc_rst_n → adc.rst_n / adc.ready → seq.adc_ready / seq.run → rx.run / pll.out → adc.clk
4. 从 J2 开始，ADC 在 SAMPLE_CLK 下采样，以 DCO 伴随数据送入 U6。接收器内部的输入时钟缓冲把同频 DCO 送至接收逻辑和 FIFO 的 WR_CLK 脚。每个写时钟沿在有样本且未满时入队。满时丢弃该样本并置溢出标志，下一条成功写入的记录携带标志，再清除待报标志。
   j2.sig → adc.ain / adc.data → rx.data / adc.dco → rx.dco / rx.dco_buf → fifo.wclk / rx.write → fifo.wr / fifo.full → rx.full
5. U7 的 SYS_CLK 同时驱动 FIFO 读口和 DMA。在 FIFO 可读且搬运端接受时，DMA 取出一项并送主机。读出记录接口包含可读指示。
   osc.sys → fifo.rclk / osc.sys → dma.clk / fifo.record → dma.rd / dma.pop → fifo.pop / dma.out → host.rx
6. 运行中失去规定的 PG、LOCK、配置完成或 ADC_READY，U8 撤销 CAP_PERMIT、复位 ADC 并关闭受控电源。接收端异步禁止采集，重新放行要经 DCO 域同步。故障码锁存到合格的人工重试。接近失效的最后一拍取决于同步和时序，实现中需验证。
   seq.code → svc.code / svc.retry → seq.retry / pmic.pg → seq.pg / pll.lock → seq.lock / cfg.done → seq.done / adc.ready → seq.adc_ready / seq.run → rx.run / seq.adc_rst_n → adc.rst_n

原创板级功能设计。图中 U 号是功能位置。各轨电压、负载、门限、时延和规定上电顺序取决于最终器件。采集许可控制写侧。停采时 FIFO 中待传记录可在读侧仍工作时继续送出，断电时未读存量丢失。DMA 或接口在途的记录可能到达主机，也可能中断。已经交付主机的记录保留。本例没有定义逐拍无损停机或故障后最后一条有效记录的位置。U5 在复位期间 READY 默认为低，各外部条件在 U8 的常开时钟域确认。

## U8 分级放行、故障锁存与重试

U8 如何防止未就绪或已失锁的采集通道向主机继续提供样本？

1. 常开电源上电后，U8 从核心轨开始使能。位序为 EN[2:0] = {模拟、I/O、核心}。每个 PG 按本例的连续稳定窗口确认后，才进入下一阶段。
   por.start → wait_core.por / wait_core.advance → wait_io.enter / wait_io.advance → wait_ana.enter / wait_ana.advance → wait_lock.enter
2. 三路均就绪后等待 PLL_LOCK 与 CFG_DONE，同时维持 ADC 复位。随后释放 ADC_RST_N 并等待 ADC_READY。完成后才产生 CAP_PERMIT。
   wait_lock.advance → wait_adc.enter / wait_adc.advance → run.enter
3. 等待阶段若超时或已确认过的前置条件失效，进入 FAULT。运行阶段还要监视 ADC_READY。故障具有高于准入的优先级。
   wait_core.trip → trip.from_wait_core / wait_io.trip → trip.from_wait_io / wait_ana.trip → trip.from_wait_ana / wait_lock.trip → trip.from_wait_lock / wait_adc.trip → trip.from_wait_adc / run.trip → trip.from_run
4. FAULT 撤销采集许可与各路使能、对 ADC 施加复位，U8 由独立常开电源保持首个故障码。系统等待外部重试请求且确认三路 PG 全低，才重新启用核心轨。
   trip.retry → wait_core.retry

本页描述 U8 的控制策略。每个状态在条件未成立、未失效且未超时时保持。合法的 PG 窗口及超时门限随最终选用的稳压器、时钟器件和 ADC 确定。独立的 FPGA 配置流程应能在用户采集逻辑仍被禁止时完成。 FAULT 触发保护停机，主机可用维护口读取故障码，不能据该状态反推某一条在途样本的交付结果。
