// Compile-time checks against the production permission accumulator and guard.
#include "../components/klipper_client/private/MoonrakerStatus.h"
#include <string_view>
using Text = std::string_view;

constexpr bool permissionDeltas() {
  MoonrakerStatus<Text> s;
  if (s.extrudePermissionValid || s.canExtrude) return false;
  MoonrakerStatusDelta<Text> d;
  d.extrudePermission = {true, true, true}; s.apply(d);
  if (!s.extrudePermissionValid || !s.canExtrude) return false;
  s.apply({}); // an unrelated temperature delta must preserve permission
  if (!s.extrudePermissionValid || !s.canExtrude) return false;
  d.extrudePermission.allowed = false; s.apply(d);
  if (!s.extrudePermissionValid || s.canExtrude) return false;
  d.extrudePermission = {true, false, true}; s.apply(d);
  if (s.extrudePermissionValid || s.canExtrude) return false;
  s = {}; return !s.extrudePermissionValid && !s.canExtrude;
}
constexpr bool bounds() {
  for (unsigned amount = 0; amount <= 301; ++amount) {
    if (FilamentControl::value(K_FILAMENT_EXTRUDE, amount) != (amount >= 1 && amount <= 50) ||
        FilamentControl::value(K_FILAMENT_RETRACT, amount) != (amount >= 1 && amount <= 50) ||
        FilamentControl::value(K_FILAMENT_HEAT, amount) != (amount <= 300)) return false;
  }
  return !FilamentControl::value(K_FILAMENT_EXTRUDE, UINT32_MAX) &&
         !FilamentControl::value(K_FILAMENT_HEAT, UINT32_MAX) &&
         !FilamentControl::value(static_cast<klipper_filament_action_t>(99), 10);
}
constexpr bool queuedGuards() {
  const auto allowed = [](bool connected, Text state, Text expected,
                          unsigned epoch, unsigned generation, unsigned job,
                          klipper_filament_action_t action, bool valid, bool hot) {
    return FilamentControl::bindingCurrent(connected, state, expected, epoch, 4,
                                          generation, 2, job, 0, action, valid, hot);
  };
  for (Text state : {Text("standby"), Text("complete"), Text("cancelled"), Text("paused")}) {
    if (!allowed(true, state, state, 4, 2, 0, K_FILAMENT_EXTRUDE, true, true) ||
        !allowed(true, state, state, 4, 2, 0, K_FILAMENT_RETRACT, true, true) ||
        !allowed(true, state, state, 4, 2, 0, K_FILAMENT_HEAT, false, false) ||
        allowed(true, state, state, 4, 2, 0, K_FILAMENT_EXTRUDE, true, false) ||
        allowed(true, state, state, 4, 2, 0, K_FILAMENT_RETRACT, false, true)) return false;
  }
  for (Text state : {Text("printing"), Text("error"), Text("shutdown"), Text("startup"), Text("")})
    if (allowed(true, state, state, 4, 2, 0, K_FILAMENT_HEAT, true, true)) return false;
  return !allowed(false,"paused","paused",4,2,0,K_FILAMENT_EXTRUDE,true,true) &&
         !allowed(true,"paused","paused",4,3,0,K_FILAMENT_EXTRUDE,true,true) &&
         !allowed(true,"paused","paused",4,2,1,K_FILAMENT_EXTRUDE,true,true) &&
         !allowed(true,"printing","paused",4,2,0,K_FILAMENT_EXTRUDE,true,true) &&
         !allowed(true,"paused","paused",5,2,0,K_FILAMENT_EXTRUDE,true,true);
}
static_assert(permissionDeltas());
static_assert(bounds());
static_assert(queuedGuards());
