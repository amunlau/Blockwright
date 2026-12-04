# 跨时钟域样本采集链

## 采集链与两侧握手

一个样本什么时候写入，又在什么时候被读走？

1. 生产端给出载荷和 valid。写时钟上升沿同时采到 valid 与写侧 ready 时，FIFO 接收这一项。写侧暂停期间，生产端保持同一拍数据。
   producer.samples → async_fifo.wr_data / async_fifo.wr_ready → producer.ready
2. FIFO 在读域指示数据有效。消费端在读时钟上升沿以 ready 接受队首项。若消费端暂停，队首保持，尚有空间时写侧仍可接收后续样本。
   async_fifo.rd_data → consumer.samples / consumer.ready → async_fifo.rd_ready

本例选用可暂停的生产端和 16 项 × 32 位 FIFO。两个时钟独立，写入与读出之间没有固定的拍数关系。

## 异步 FIFO 内部的指针跨域

载荷留在存储体中，两侧如何知道何时可以继续？

1. 写侧推进写指针，将其 Gray 表示送到读域的同步级。读域结合本地读指针和同步后的写位置判断可读状态。
   write_ptr.gray → sync_w.d / sync_w.q → read_ptr.wgray_sync
2. 读侧取走队首并更新读指针，反方向的同步级把读位置送回写侧。写侧结合本地写指针判定空间，释放写侧回压。
   read_ptr.gray → sync_r.d / sync_r.q → write_ptr.rgray_sync

同步的是 5 位指针，32 位载荷保存在双口存储体。该图给出设计机制，具体同步约束和时序收敛需按目标工程检查。
