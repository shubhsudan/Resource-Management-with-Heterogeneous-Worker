#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <unordered_map>

#include "core/engine.hpp"
#include "scheduler/random_scheduler.hpp"

namespace {
using namespace kumo;
constexpr double tolerance = 1e-9;

void require(bool condition, const std::string& message) {
    if (!condition) throw std::runtime_error(message);
}

bool near(double actual, double expected) {
    return std::isfinite(actual) && std::abs(actual - expected) <= tolerance;
}

struct Observation {
    TimePoint execution_start = 0.0;
    TimePoint completion = 0.0;
    Duration duration() const { return completion - execution_start; }
};

Observation run(double cpu_capacity, const std::string& trace_path) {
    FunctionProfile function;
    function.id = 1;
    function.tenant = 1;
    function.owner = 1;
    function.resources = ResourceConfig{0.5, 128, 10};
    function.cold_start_time = 3.0;
    function.warm_start_time = 1.0;
    // Retain the idle container so its last_used is an independent finish check.
    function.idle_timeout = 0.0;

    PlatformState platform;
    platform.add_function(function);
    const WorkerId worker_id = platform.add_worker(ResourceConfig{cpu_capacity, 4096, 200});
    require(platform.can_host(worker_id, function), "invocation must fit on the sole worker");

    const Invocation invocation(1, function.id, function.tenant, function.owner, 7.0, 10.0);
    Engine engine(std::move(platform), std::make_unique<RandomScheduler>(123));
    TraceLogger::init(trace_path);
    require(TraceLogger::enabled(), "cannot open trace: " + trace_path);
    engine.enqueue_invocation(invocation);

    // Inspect execution through the public state API, before completion.
    engine.run_until(invocation.arrival_time() + function.cold_start_time);
    const auto& executing = engine.platform().worker_view(worker_id);
    require(executing.active_invocations == 1, "invocation did not begin execution");
    require(near(executing.used.cpu_cores, function.resources.cpu_cores) &&
            executing.used.memory_mb == function.resources.memory_mb &&
            executing.used.storage_mb == function.resources.storage_mb,
            "execution did not allocate the configured resources");
    require(executing.containers.size() == 1 && executing.containers.front().busy,
            "expected one busy container during execution");

    engine.run();
    TraceLogger::shutdown(); // Flush the existing trace before reading it.

    // Read actual event timestamps; never derive duration from arrival latency.
    std::ifstream trace(trace_path);
    require(trace.is_open(), "cannot read trace: " + trace_path);
    Observation observed;
    std::size_t executions = 0;
    std::size_t completions = 0;
    std::string line;
    while (std::getline(trace, line)) {
        std::istringstream fields(line);
        std::string event;
        fields >> event;
        require(event != "[queue]" && event != "[dequeue]", "unexpected queueing");
        if (event != "[execute]" && event != "[complete]") continue;
        std::unordered_map<std::string, std::string> values;
        std::string field;
        while (fields >> field) {
            const auto separator = field.find('=');
            if (separator != std::string::npos)
                values.emplace(field.substr(0, separator), field.substr(separator + 1));
        }
        require(std::stoull(values.at("inv")) == invocation.id(), "wrong invocation in trace");
        require(std::stoull(values.at("func")) == function.id, "wrong function in trace");
        require(std::stoull(values.at("worker")) == worker_id, "wrong worker in trace");
        const double timestamp = std::stod(values.at("t"));
        if (event == "[execute]") {
            observed.execution_start = timestamp;
            ++executions;
        } else {
            observed.completion = timestamp;
            ++completions;
        }
    }
    require(executions == 1 && completions == 1, "expected exactly one execute and complete event");
    require(near(observed.execution_start, 10.0), "unexpected execution start timestamp");
    require(near(observed.duration(), invocation.service_time()), "execution duration differs from service time");

    const auto& metrics = engine.metrics();
    require(metrics.arrivals_total() == 1 && metrics.worker_invocations().at(worker_id) == 1,
            "expected exactly one arrival and placement");
    require(metrics.cold_starts_for(function.id) == 1 && metrics.warm_starts_for(function.id) == 0,
            "expected exactly one cold start");
    require(engine.num_failed_invocations() == 0 && metrics.drops_total() == 0,
            "invocation failed or was dropped");
    require(near(metrics.mean_latency_for_tenant(function.tenant), 13.0),
            "expected end-to-end latency to include the cold-start delay");

    const auto& finished = engine.platform().worker_view(worker_id);
    require(finished.active_invocations == 0 && near(finished.used.cpu_cores, 0.0) &&
            finished.used.memory_mb == 0 && finished.used.storage_mb == 0,
            "resources were not fully released");
    require(finished.containers.size() == 1 && !finished.containers.front().busy &&
            finished.containers.front().lifetime_invocations == 1 &&
            near(finished.containers.front().last_used, observed.completion) &&
            near(engine.now(), observed.completion), "completion state does not match trace");

    std::cout << std::fixed << std::setprecision(1)
              << invocation.id() << ',' << function.id << ',' << worker_id << ','
              << finished.capacity.cpu_cores << ',' << invocation.service_time() << ','
              << observed.execution_start << ',' << observed.completion << ','
              << observed.duration() << '\n';
    return observed;
}
} // namespace

int main(int argc, char** argv) {
    try {
        require(argc <= 2, "usage: test_execution_duration_baseline [trace-path-prefix]");
        const std::string prefix = argc == 2 ? argv[1] : "execution_duration_baseline";
        std::cout << "invocation_id,function_id,worker_id,worker_cpu_capacity,service_time,"
                     "execution_start,completion,execution_duration\n";
        const auto a = run(2.0, prefix + "_cpu2.trace");
        const auto b = run(4.0, prefix + "_cpu4.trace");
        require(near(a.duration(), b.duration()), "execution durations differ between capacities");
        std::cout << "[EXECUTION DURATION BASELINE PASS]\n";
        return 0;
    } catch (const std::exception& error) {
        kumo::TraceLogger::shutdown();
        std::cerr << "[EXECUTION DURATION BASELINE FAIL] " << error.what() << '\n';
        return 1;
    }
}
