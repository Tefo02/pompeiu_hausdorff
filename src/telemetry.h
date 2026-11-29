#ifndef PHD_TELEMETRY_H
#define PHD_TELEMETRY_H

#include "geometric_bounds.h"
#include <cstdint>

namespace phd {
namespace telemetry {

struct ExecutionTelemetry {
    uint64_t subdivided_faces = 0;
    uint64_t ida_iterations = 0; // IDA* passes (0 for best-first)
    geometry::BoundCallStatistics bound_stats;
};

void record_initial_bounds(const geometry::BoundCallStatistics& stats);

void record_search_metrics(uint64_t subdivided_faces, const geometry::BoundCallStatistics& stats);

void record_last_execution(uint64_t subdivided_faces, const geometry::BoundCallStatistics& stats);

const ExecutionTelemetry& get_last_execution();

void record_ida_iterations(uint64_t iterations);

void reset_telemetry();

} // namespace telemetry
} // namespace phd

#endif // PHD_TELEMETRY_H
