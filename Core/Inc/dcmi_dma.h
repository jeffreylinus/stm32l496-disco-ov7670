// Core/Inc/dcmi_dma.h
#ifndef DCMI_DMA_H
#define DCMI_DMA_H

#include "main.h"

HAL_StatusTypeDef dcmi_dma_start_snapshot(void);
HAL_StatusTypeDef dcmi_dma_start_continuous(void);
uint8_t  dcmi_dma_is_frame_ready(void);
void     dcmi_dma_set_frame_ready(void);  // Manually set frame ready flag
void     dcmi_dma_clear_frame_ready(void);  // Clear frame ready flag
uint32_t *dcmi_dma_get_frame_buffer(void);

#endif
