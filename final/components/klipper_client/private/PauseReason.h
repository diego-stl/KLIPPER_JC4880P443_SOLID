#pragma once
#include "../include/klipper_pause.h"
#include <stdint.h>

namespace PauseReason {
template <typename Text>
constexpr bool requestAllowed(bool connected, const Text &state,
                              uint32_t generation, uint32_t expected_generation,
                              uint32_t job, uint32_t expected_job,
                              uint32_t epoch, uint32_t expected_epoch) {
  return connected && generation && generation == expected_generation &&
         job && job == expected_job && state == "printing" && epoch == expected_epoch;
}
template <typename Text> constexpr klipper_pause_source_t source(const Text &value) {
  return value == "sensor" ? K_PAUSE_FILAMENT_SENSOR : value == "gcode" ? K_PAUSE_GCODE
       : value == "web" ? K_PAUSE_WEB : value == "screen" ? K_PAUSE_SCREEN
       : value == "ai" ? K_PAUSE_AI : K_PAUSE_UNKNOWN;
}
template <typename Text> struct Report {
  bool active{};
  uint32_t sequence{};
  klipper_pause_source_t source{K_PAUSE_UNKNOWN};
  Text filename{}, reason{}, detail{};
};
template <typename Text> struct Field {
  bool present{}, valid{};
  Report<Text> report;
};
// Reports are atomic macro dictionaries, tied to one file and pause sequence.
// A local HTTP acknowledgement is only evidence of a request, never proof that
// it caused a concurrent external pause. Explicit host reports take priority.
template <typename Text> struct Tracker {
  Text state{}, filename{}, reason{}, detail{};
  klipper_pause_source_t origin{K_PAUSE_UNKNOWN};
  bool confirmed{};
  uint32_t highwater{}, request_id{};
  uint64_t candidate_at{}, request_at{};
  bool candidate_valid{}, request_ack{}, request_transition{};
  Report<Text> candidate{};
  static constexpr uint64_t window = 30000;

  constexpr void clearReason() {
    origin = K_PAUSE_UNKNOWN; confirmed = false; reason = {}; detail = {};
  }
  constexpr void cancelRequest() {
    request_id = 0; request_ack = request_transition = false;
  }
  constexpr void expire(uint64_t now) {
    if (request_id && now - request_at > window) cancelRequest();
    if (candidate_valid && state != "paused" && now - candidate_at > window)
      candidate_valid = false;
  }
  constexpr void localRequest(uint32_t id, uint64_t now) {
    cancelRequest(); request_id = id; request_at = now;
  }
  constexpr void applyReason(uint64_t now) {
    expire(now);
    if (state != "paused") return;
    if (candidate_valid && candidate.active && candidate.filename == filename && candidate.source != K_PAUSE_UNKNOWN) {
      origin = candidate.source; confirmed = true;
      reason = candidate.reason; detail = candidate.detail;
    } else if (!confirmed && request_id && request_ack && request_transition) {
      origin = K_PAUSE_SCREEN; reason = "manual"; detail = {};
    }
  }
  constexpr void localResult(uint32_t id, bool accepted, uint64_t now) {
    if (!id || id != request_id) return;
    if (!accepted) {
      cancelRequest();
      if (!confirmed) clearReason();
    } else request_ack = true;
    applyReason(now);
  }
  constexpr void update(const Text &next, const Text &file,
                        const Field<Text> &field, uint64_t now) {
    expire(now);
    const bool changed_file = filename != file;
    const bool entering_pause = next == "paused" && (state != "paused" || changed_file);
    if (changed_file) {
      candidate_valid = false; cancelRequest(); clearReason();
    }
    if (next != "paused") {
      clearReason();
      if (state == "paused" || next != "printing") {
        candidate_valid = false; cancelRequest();
      }
    } else if (entering_pause) {
      clearReason(); request_transition = request_id != 0;
    }
    state = next; filename = file;
    if (field.present) {
      if (!field.valid) {
        candidate_valid = false; clearReason();
      } else if (field.report.sequence >= highwater) {
        const bool fresh = field.report.sequence > highwater;
        highwater = field.report.sequence;
        if (!field.report.active) {
          candidate_valid = false; clearReason();
        } else if (fresh && field.report.filename == filename &&
                   (state == "printing" || state == "paused")) {
          clearReason();
          candidate = field.report; candidate_valid = true; candidate_at = now;
        }
      }
    }
    applyReason(now);
  }
};
} // namespace PauseReason
