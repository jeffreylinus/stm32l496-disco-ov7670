#ifndef OV7670_SETUP_H
#define OV7670_SETUP_H

#include "main.h"   // or "stm32l4xx_hal.h" if you prefer

#ifdef __cplusplus
extern "C" {
#endif

HAL_StatusTypeDef ov7670_init(void);
HAL_StatusTypeDef ov7670_read_aec_agc(uint8_t *aec_val, uint8_t *gain_val);
HAL_StatusTypeDef ov7670_set_manual_exposure_gain(uint8_t exposure, uint8_t gain);

#ifdef __cplusplus
}
#endif

#endif // OV7670_SETUP_H
