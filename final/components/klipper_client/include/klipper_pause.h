#pragma once

typedef enum {
  K_PAUSE_UNKNOWN,
  K_PAUSE_FILAMENT_SENSOR,
  K_PAUSE_GCODE,
  K_PAUSE_WEB,
  K_PAUSE_SCREEN,
  K_PAUSE_AI
} klipper_pause_source_t;
