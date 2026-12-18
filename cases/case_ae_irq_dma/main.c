/* 案例 AE：合成固件夹具（不提供 ELF）——引脚/时钟与目标 F407 一致，中断/DMA 还是 F103 的。 */
#define TARGET_MCU "STM32F407VGT6"
#define HSE_VALUE ((uint32_t)8000000)
/* 让夹具可被当成 C 读：这里只声明门禁会抽取的符号。 */
#define USB_LP_CAN1_RX0_IRQn 20
#define DMA1_Channel5 0x40020000u
#define DMA_CHANNEL_4 4u
typedef struct { unsigned Instance; struct { unsigned Channel; } Init; } dma_handle_t;
static dma_handle_t hdma_usart1_rx;
static void NVIC_EnableIRQ(int irq) { (void)irq; }

typedef struct { const char *signal; const char *pin; unsigned char af; } pin_cfg_t;
static const pin_cfg_t g_pin_cfg[] = {
    {"CAN1_TX", "PB9", 9},
    {"CAN1_RX", "PB8", 9},
    {"USB_DM", "PA11", 10},
    {"USB_DP", "PA12", 10},
};

RCC_PLLCFGR = (8UL << 0) | (336UL << 6) | (0UL << 16) | (1UL << 22) | (7UL << 24);
cfgr |= (0UL << 4);
cfgr |= (5UL << 10);
cfgr |= (4UL << 13);

static void probe_legacy_irq_dma(void) {
    NVIC_EnableIRQ(USB_LP_CAN1_RX0_IRQn);      /* F103 的中断名，F407 向量表没有 */
    hdma_usart1_rx.Instance = DMA1_Channel5;    /* F103 的 DMA1 通道，不是 F407 的 USART1_RX 映射 */
    hdma_usart1_rx.Init.Channel = DMA_CHANNEL_4; /* 即使补 channel，controller/stream 仍不对 */
}
