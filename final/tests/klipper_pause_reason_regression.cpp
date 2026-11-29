#include "../components/klipper_client/private/PauseReason.h"
#include <string_view>
using Text = std::string_view;
using Tracker = PauseReason::Tracker<Text>;
using Field = PauseReason::Field<Text>;
constexpr Field report(unsigned sequence, klipper_pause_source_t source,
                       Text file = "part.gcode", bool active = true) {
  return {true, true, {active, sequence, source, file, "manual", "Detail"}};
}
constexpr bool attributedSources() {
  for (auto source : {K_PAUSE_FILAMENT_SENSOR,K_PAUSE_GCODE,K_PAUSE_WEB,K_PAUSE_SCREEN,K_PAUSE_AI}) {
    Tracker t;
    t.update("printing", "part.gcode", {}, 1);
    t.update("paused", "part.gcode", report(1, source), 2);
    if (t.origin != source || !t.confirmed || t.detail != "Detail") return false;
    t.update("paused", "part.gcode", {}, 3);
    if (t.origin != source || !t.confirmed) return false;
  }
  return PauseReason::source(Text("nonsense")) == K_PAUSE_UNKNOWN;
}
constexpr bool orderingAndReconnect() {
  Tracker before;
  before.update("printing", "part.gcode", report(1,K_PAUSE_GCODE), 1);
  before.update("paused", "part.gcode", {}, 2);
  if (before.origin != K_PAUSE_GCODE) return false;
  Tracker after;
  after.update("paused", "part.gcode", {}, 1);
  if (after.origin != K_PAUSE_UNKNOWN) return false;
  after.update("paused", "part.gcode", report(1,K_PAUSE_AI), 2);
  if (after.origin != K_PAUSE_AI) return false;
  Tracker reconnect;
  reconnect.update("paused", "part.gcode", report(1,K_PAUSE_WEB), 1);
  if (reconnect.origin != K_PAUSE_WEB || !reconnect.confirmed) return false;
  reconnect = {};
  reconnect.update("paused", "part.gcode", {}, 1);
  return reconnect.origin == K_PAUSE_UNKNOWN;
}
constexpr bool oldReportsDoNotLeak() {
  Tracker t;
  t.update("paused", "part.gcode", report(10,K_PAUSE_WEB), 1);
  t.update("printing", "part.gcode", {}, 2);
  t.update("paused", "part.gcode", report(10,K_PAUSE_WEB), 3);
  if (t.origin != K_PAUSE_UNKNOWN) return false;
  t.update("paused", "part.gcode", report(11,K_PAUSE_AI), 4);
  if (t.origin != K_PAUSE_AI) return false;
  t.update("paused", "part.gcode", report(10,K_PAUSE_WEB), 5);
  if (t.origin != K_PAUSE_AI) return false;
  t.update("paused", "part.gcode", report(11,K_PAUSE_UNKNOWN,"",false), 6);
  if (t.origin != K_PAUSE_UNKNOWN) return false;
  t.update("paused", "part.gcode", report(11,K_PAUSE_AI), 7);
  if (t.origin != K_PAUSE_UNKNOWN) return false;
  t.update("paused", "part.gcode", report(12,K_PAUSE_AI), 8);
  t.update("paused", "part.gcode", report(13,K_PAUSE_UNKNOWN), 9);
  if (t.origin != K_PAUSE_UNKNOWN || t.confirmed) return false;
  t.update("paused", "other.gcode", report(14,K_PAUSE_AI), 10);
  return t.origin == K_PAUSE_UNKNOWN;
}
constexpr bool staleAndInvalid() {
  Tracker t;
  t.update("printing", "part.gcode", report(1,K_PAUSE_GCODE), 1);
  t.update("paused", "part.gcode", {}, Tracker::window + 2);
  if (t.origin != K_PAUSE_UNKNOWN) return false;
  t.update("paused", "part.gcode", report(2,K_PAUSE_AI), Tracker::window + 3);
  t.update("paused", "part.gcode", {true,false,{}}, Tracker::window + 4);
  if (t.origin != K_PAUSE_UNKNOWN) return false;
  t.update("complete", "part.gcode", {}, Tracker::window + 5);
  t.update("paused", "part.gcode", report(2,K_PAUSE_AI), Tracker::window + 6);
  return t.origin == K_PAUSE_UNKNOWN;
}
constexpr bool localRequestsAreNotConfirmedCauses() {
  Tracker t;
  t.update("printing", "part.gcode", {}, 1);
  t.localRequest(42,2);
  t.localResult(42,true,3);
  if (t.origin != K_PAUSE_UNKNOWN) return false;
  t.update("paused", "part.gcode", {}, 4);
  if (t.origin != K_PAUSE_SCREEN || t.confirmed) return false;
  t.update("paused", "part.gcode", report(1,K_PAUSE_FILAMENT_SENSOR), 5);
  t.localResult(42,true,6);
  if (t.origin != K_PAUSE_FILAMENT_SENSOR || !t.confirmed) return false;
  t.update("printing", "part.gcode", {}, 7);
  t.localRequest(43,8);
  t.update("paused", "part.gcode", {}, 9);
  t.localResult(43,false,10); // rejected/UNKNOWN cannot credit the screen
  if (t.origin != K_PAUSE_UNKNOWN) return false;
  t.update("printing", "part.gcode", {}, 11);
  t.localRequest(44,12);
  t.update("paused", "part.gcode", {}, Tracker::window+13);
  t.localResult(44,true,Tracker::window+14);
  if (t.origin != K_PAUSE_UNKNOWN) return false;
  t = {};
  t.localResult(42,true,0); // late response from the old connection
  return t.origin == K_PAUSE_UNKNOWN;
}
static_assert(attributedSources());
static_assert(orderingAndReconnect());
static_assert(oldReportsDoNotLeak());
static_assert(staleAndInvalid());
static_assert(localRequestsAreNotConfirmedCauses());
static_assert(PauseReason::requestAllowed(true, Text("printing"), 2, 2, 7, 7, 4, 4));
static_assert(!PauseReason::requestAllowed(false, Text("printing"), 2, 2, 7, 7, 4, 4));
static_assert(!PauseReason::requestAllowed(true, Text("paused"), 2, 2, 7, 7, 4, 4));
static_assert(!PauseReason::requestAllowed(true, Text("printing"), 3, 2, 7, 7, 4, 4));
static_assert(!PauseReason::requestAllowed(true, Text("printing"), 2, 2, 8, 7, 4, 4));
static_assert(!PauseReason::requestAllowed(true, Text("printing"), 2, 2, 7, 7, 5, 4));
static_assert(!PauseReason::requestAllowed(true, Text("printing"), 2, 2, 0, 0, 4, 4));
