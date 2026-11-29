#pragma once
#include "../include/klipper_filament.h"
#include <stdint.h>

namespace FilamentControl {
struct Permission {
  bool present{}, valid{}, allowed{};
};
constexpr bool value(klipper_filament_action_t action, unsigned amount) {
  return action == K_FILAMENT_HEAT ? amount <= KLIPPER_FILAMENT_MAX_TEMP
       : (action == K_FILAMENT_EXTRUDE || action == K_FILAMENT_RETRACT) &&
         amount >= KLIPPER_FILAMENT_MIN_MM && amount <= KLIPPER_FILAMENT_MAX_MM;
}
template <typename Text>
constexpr bool stateAllowed(const Text &state) {
  return state == "standby" || state == "complete" ||
         state == "cancelled" || state == "paused";
}
template <typename Text>
constexpr bool bindingCurrent(bool connected, const Text &state,
                              const Text &expected_state, uint32_t epoch,
                              uint32_t expected_epoch, uint32_t generation,
                              uint32_t expected_generation, uint32_t job,
                              uint32_t expected_job,
                              klipper_filament_action_t action,
                              bool permission_valid, bool can_extrude) {
  return connected && generation && generation == expected_generation &&
         job == expected_job && state == expected_state &&
         epoch == expected_epoch && stateAllowed(state) &&
         (action == K_FILAMENT_HEAT ||
          ((action == K_FILAMENT_EXTRUDE || action == K_FILAMENT_RETRACT) &&
           permission_valid && can_extrude));
}
} // namespace FilamentControl
