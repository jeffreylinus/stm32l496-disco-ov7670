#include "main.h"
#include "dcmi_dma.h"
#include <string.h>
#include <stdio.h>

extern DCMI_HandleTypeDef hdcmi;
extern UART_HandleTypeDef huart2;

// Adjust if you change resolution or format
#define CAM_WIDTH            320
#define CAM_HEIGHT           240
#define CAM_BYTES_PER_PIXEL  2   // YUV422 / RGB565
#define CAM_FRAME_BYTES      (CAM_WIDTH * CAM_HEIGHT * CAM_BYTES_PER_PIXEL)
#define CAM_FRAME_WORDS      (CAM_FRAME_BYTES / 4)

// Frame buffer in RAM
static uint32_t dcmi_frame_buffer[CAM_FRAME_WORDS];

// Flag set when a frame is fully transferred
static volatile uint8_t dcmi_frame_ready = 0;

static void dbg_print(const char *s)
{
    HAL_UART_Transmit(&huart2, (uint8_t *)s, strlen(s), HAL_MAX_DELAY);
}

HAL_StatusTypeDef dcmi_dma_start_snapshot(void)
{
    dcmi_frame_ready = 0;

    return HAL_DCMI_Start_DMA(&hdcmi,
                              DCMI_MODE_SNAPSHOT,
                              (uint32_t)dcmi_frame_buffer,
                              CAM_FRAME_WORDS);
}

HAL_StatusTypeDef dcmi_dma_start_continuous(void)
{
    dcmi_frame_ready = 0;

    return HAL_DCMI_Start_DMA(&hdcmi,
                              DCMI_MODE_CONTINUOUS,
                              (uint32_t)dcmi_frame_buffer,
                              CAM_FRAME_WORDS);
}

uint8_t dcmi_dma_is_frame_ready(void)
{
    return dcmi_frame_ready;
}

void dcmi_dma_set_frame_ready(void)
{
    dcmi_frame_ready = 1;
}

void dcmi_dma_clear_frame_ready(void)
{
    dcmi_frame_ready = 0;
}

uint32_t *dcmi_dma_get_frame_buffer(void)
{
    return dcmi_frame_buffer;
}

/**
 * Called by HAL from DCMI IRQ when a frame transfer completes.
 */
void HAL_DCMI_FrameEventCallback(DCMI_HandleTypeDef *hdcmi_)
{
    if (hdcmi_ != &hdcmi) return;

    // Check if DMA is actually complete before marking frame as ready
    uint32_t ndtr = hdcmi_->DMA_Handle->Instance->CNDTR;
    if (ndtr != 0) {
        // DMA not complete yet - frame interrupt fired prematurely
        char buf[128];
        snprintf(buf, sizeof(buf), 
                 "FRAME_CB: Premature! DMA_NDTR=%u (not complete yet)\r\n",
                 (unsigned int)ndtr);
        dbg_print(buf);
        return;  // Don't set frame_ready yet
    }

    dcmi_frame_ready = 1;

    char buf[256];
    snprintf(buf, sizeof(buf),
             "FRAME_CB: DCMI_State=0x%02x DMA_State=0x%02x Err=0x%08x\r\n",
             (unsigned int)hdcmi_->State,
             (unsigned int)hdcmi_->DMA_Handle->State,
             (unsigned int)hdcmi_->ErrorCode);
    dbg_print(buf);
    
    // Check DCMI status register
    uint32_t misr = hdcmi_->Instance->MISR;
    uint32_t risr = hdcmi_->Instance->RISR;
    uint32_t sr = hdcmi_->Instance->SR;
    snprintf(buf, sizeof(buf), "DCMI_MISR=0x%08x RISR=0x%08x SR=0x%08x\r\n", 
             (unsigned int)misr, (unsigned int)risr, (unsigned int)sr);
    dbg_print(buf);
    
    snprintf(buf, sizeof(buf), "  HSYNC=%u VSYNC=%u FNE=%u\r\n",
             (unsigned int)((sr >> 0) & 1),  // Bit 0 = HSYNC (FIXED!)
             (unsigned int)((sr >> 1) & 1),  // Bit 1 = VSYNC
             (unsigned int)((sr >> 2) & 1)); // Bit 2 = FNE
    dbg_print(buf);
    
    // Check DMA transfer count (ndtr already defined above, should be 0 here)
    snprintf(buf, sizeof(buf), "DMA_NDTR=%u (0=complete, should be 0 after transfer)\r\n", 
             (unsigned int)ndtr);
    dbg_print(buf);
    
    // Check if DMA actually transferred data
    uint32_t *buf_ptr = dcmi_dma_get_frame_buffer();
    uint32_t first_word = buf_ptr[0];
    uint32_t word_100 = buf_ptr[100];
    uint32_t last_word = buf_ptr[CAM_FRAME_WORDS - 1];
    snprintf(buf, sizeof(buf), "Buffer: [0]=0x%08x [100]=0x%08x [%d]=0x%08x\r\n", 
             (unsigned int)first_word, 
             (unsigned int)word_100,
             CAM_FRAME_WORDS - 1,
             (unsigned int)last_word);
    dbg_print(buf);
    
    // Count non-zero words
    uint32_t non_zero = 0;
    for (int i = 0; i < 100; i++) {  // Check first 100 words
        if (buf_ptr[i] != 0) non_zero++;
    }
    snprintf(buf, sizeof(buf), "Non-zero words in first 100: %u\r\n", (unsigned int)non_zero);
    dbg_print(buf);
}

/**
 * Called by HAL from DCMI IRQ on error.
 * We just log MISR; no manual flag clearing (HAL handler already does that).
 */
void HAL_DCMI_ErrorCallback(DCMI_HandleTypeDef *hdcmi_)
{
    if (hdcmi_ != &hdcmi) {
        return;
    }

    uint32_t misr = hdcmi_->Instance->MISR;
    uint32_t risr = hdcmi_->Instance->RISR;  // Raw interrupt status
    uint32_t sr = hdcmi_->Instance->SR;       // Status register
    
    char buf[128];
    
    // Decode MISR bits
    snprintf(buf, sizeof(buf),
             "DCMI_ERR: MISR=0x%08x RISR=0x%08x SR=0x%08x\r\n",
             (unsigned int)misr, (unsigned int)risr, (unsigned int)sr);
    dbg_print(buf);
    
    // Decode specific error bits
    if (misr & 0x08) {  // DCMI_MIS_ERR_MIS - Synchronization error
        snprintf(buf, sizeof(buf), "  -> SYNC ERROR: VSYNC/HSYNC signals not detected!\r\n");
        dbg_print(buf);
    }
    if (misr & 0x10) {  // DCMI_MIS_OVR_MIS - Overrun error
        snprintf(buf, sizeof(buf), "  -> OVERRUN ERROR: FIFO overflow!\r\n");
        dbg_print(buf);
    }
    
    // Check status register for signal states
    snprintf(buf, sizeof(buf), "  -> HSYNC=%u VSYNC=%u FNE=%u\r\n",
             (unsigned int)((sr >> 0) & 1),  // Bit 0 = HSYNC (FIXED!)
             (unsigned int)((sr >> 1) & 1),  // Bit 1 = VSYNC
             (unsigned int)((sr >> 2) & 1)); // Bit 2 = FNE (FIFO not empty)
    dbg_print(buf);
}
