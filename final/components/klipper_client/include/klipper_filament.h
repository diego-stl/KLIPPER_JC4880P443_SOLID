#pragma once

typedef enum {
  K_FILAMENT_EXTRUDE,
  K_FILAMENT_RETRACT,
  K_FILAMENT_HEAT
} klipper_filament_action_t;

enum { KLIPPER_FILAMENT_MIN_MM = 1, KLIPPER_FILAMENT_MAX_MM = 50,
       KLIPPER_FILAMENT_MAX_TEMP = 300 };
