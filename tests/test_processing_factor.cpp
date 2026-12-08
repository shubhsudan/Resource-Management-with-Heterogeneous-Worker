#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <limits>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>

#include "core/experiment_runner.hpp"
#include "scheduler/random_scheduler.hpp"

namespace {
using namespace kumo;
void require(bool condition, const std::string& message) {
    if (!condition) throw std::runtime_error(message);
}
bool near(double a, double b) {
    return std::isfinite(a) && std::abs(a - b) <= 1e-9;
}
template<class Action> void rejects(Action action) {
    bool rejected = false;
    try { action(); } catch (const std::invalid_argument&) { rejected = true; }
    require(rejected, "invalid factor was not rejected");
}

struct Record {
    WorkerId worker = 0;
    double start = 0, finish = 0, reference = 0, factor = 0, effective = 0;
    int starts = 0, finishes = 0;
};

std::map<InvocationId, Record> read_trace(const std::string& path) {
    std::ifstream input(path);
    require(input.is_open(), "cannot read trace");
    std::map<InvocationId, Record> records;
    std::string line;
    while (std::getline(input, line)) {
        std::istringstream tokens(line);
        std::string event, field;
        tokens >> event;
        require(event != "[queue]" && event != "[dequeue]", "unexpected queueing");
        if (event != "[execute]" && event != "[complete]") continue;
        std::map<std::string, std::string> values;
        while (tokens >> field) {
            const auto split = field.find('=');
            if (split != std::string::npos)
                values.emplace(field.substr(0, split), field.substr(split + 1));
        }
        require(std::stoul(values.at("func")) == 1, "unexpected function");
        auto& record = records[std::stoull(values.at("inv"))];
        const auto worker = static_cast<WorkerId>(std::stoul(values.at("worker")));
        if (event == "[execute]") {
            record.worker = worker;
            record.start = std::stod(values.at("t"));
            record.reference = std::stod(values.at("reference_service_time"));
            record.factor = std::stod(values.at("processing_factor"));
            record.effective = std::stod(values.at("effective_service_time"));
            ++record.starts;
        } else {
            require(record.starts == 1 && record.worker == worker, "completion placement mismatch");
            record.finish = std::stod(values.at("t"));
            ++record.finishes;
        }
    }
    return records;
}

void check_record(const Record& record, double factor, double expected) {
    require(record.starts == 1 && record.finishes == 1, "invocation did not complete exactly once");
    // reference is read from the engine's stored invocation at actual execution.
    require(near(record.reference, 10.0), "engine mutated reference service time");
    require(near(record.factor, factor), "wrong selected worker factor");
    require(near(record.effective, expected), "wrong derived duration");
    require(near(record.finish - record.start, expected), "wrong observed execution interval");
}

void engine_case(double factor, double expected, const std::string& path, bool two_workers = false) {
    PlatformState platform;
    FunctionProfile function;
    function.id = function.tenant = function.owner = 1;
    function.resources = ResourceConfig{0.5, 128, 10};
    function.cold_start_time = 3.0;
    function.warm_start_time = 1.0;
    function.idle_timeout = 0.0;
    platform.add_function(function);
    platform.add_worker(ResourceConfig{2.0, 4096, 200}, factor);
    if (two_workers) platform.add_worker(ResourceConfig{4.0, 4096, 200}, factor);
    Engine engine(std::move(platform), std::make_unique<RandomScheduler>(123));
    const Invocation invocation(1, 1, 1, 1, 7.0, 10.0);
    engine.enqueue_invocation(invocation);
    if (two_workers) engine.enqueue_invocation(Invocation(2, 1, 1, 1, 47.0, 10.0));
    TraceLogger::init(path);
    require(TraceLogger::enabled(), "cannot open trace");
    engine.run();
    TraceLogger::shutdown();
    const auto records = read_trace(path);
    require(records.size() == (two_workers ? 2u : 1u), "unexpected execution count");
    require(records.count(invocation.id()) == 1, "missing invocation ID");
    require(near(invocation.service_time(), 10.0), "caller reference service time changed");
    require(engine.num_failed_invocations() == 0 && engine.metrics().drops_total() == 0,
            "unexpected failure or drop");
    require(engine.metrics().arrivals_total() == records.size(), "arrival count mismatch");
    std::set<WorkerId> selected;
    for (const auto& entry : records) {
        const auto& record = entry.second;
        check_record(record, factor, expected);
        selected.insert(record.worker);
        const auto& worker = engine.platform().worker_view(record.worker);
        require(worker.active_invocations == 0 && near(worker.used.cpu_cores, 0.0) &&
                worker.used.memory_mb == 0 && worker.used.storage_mb == 0,
                "resources not released");
        require(worker.containers.size() == 1 && !worker.containers.front().busy &&
                near(worker.containers.front().last_used, record.finish), "wrong completion state");
        std::cout << entry.first << ',' << record.worker << ',' << worker.capacity.cpu_cores << ','
                  << record.reference << ',' << record.factor << ',' << record.effective << ','
                  << record.start << ',' << record.finish << ',' << record.finish - record.start << '\n';
    }
    require(selected.size() == (two_workers ? 2u : 1u), "CPU independence case must exercise both workers");
}

void configuration_cases(const std::string& prefix) {
    std::istringstream empty;
    const auto defaults = parse_experiment_config(empty);
    require(near(defaults.worker_processing_factor, 1.0) &&
            near(defaults.hetero_small_processing_factor, 1.0), "config defaults changed");
    const auto old = load_experiment_config("configs/hetero_example.cfg");
    require(near(old.worker_processing_factor, 1.0) && near(old.hetero_small_processing_factor, 1.0),
            "old small-capacity configuration implicitly changes processing");

    // Exercise parser -> real ExperimentRunner -> actual engine events.
    for (int mode = 0; mode < 3; ++mode) {
        std::istringstream input("scheduler=random\nnum_tenants=1\nnum_workers=1\n"
            "total_invocations=1\nbatch_size=1\nseed=123\nidle_timeout=0\n"
            "service_time.model=fixed\nservice_time.fixed=10\n"
            "worker.processing_factor=2\nhetero.small_processing_factor=0.5\n"
            "hetero.small_frac=1\nhetero.small_cpu_scale=1\nhetero.small_mem_scale=1\n");
        auto config = parse_experiment_config(input);
        config.hetero_enabled = mode != 0;
        if (mode == 2) config.hetero_small_frac = 0.0;
        config.trace_enabled = true;
        config.trace_file = prefix + "_config" + std::to_string(mode) + ".trace";
        ExperimentRunner::run(config);
        const auto records = read_trace(config.trace_file);
        require(records.size() == 1, "configured invocation missing");
        check_record(records.begin()->second, mode == 1 ? 0.5 : 2.0, mode == 1 ? 20.0 : 5.0);
        require(records.begin()->second.worker == 0, "unexpected configured worker");
    }
}

void invalid_cases() {
    for (double invalid : {0.0, -1.0, std::numeric_limits<double>::infinity(),
                           std::numeric_limits<double>::quiet_NaN()}) {
        PlatformState platform;
        rejects([&] { platform.add_worker(ResourceConfig{2.0, 4096, 200}, invalid); });
        require(platform.num_workers() == 0, "invalid insertion changed platform");
        platform.add_worker(ResourceConfig{2.0, 4096, 200});
        platform.mutable_worker(0).processing_factor = invalid;
        FunctionProfile function;
        function.id = 1;
        platform.add_function(function);
        Engine engine(std::move(platform), std::make_unique<RandomScheduler>(123));
        engine.enqueue_invocation(Invocation(1, 1, 1, 1, 0.0, 10.0));
        rejects([&] { engine.run(); });
    }
    for (const auto* key : {"worker.processing_factor", "hetero.small_processing_factor"}) {
        for (const auto* value : {"0", "-1", "inf", "nan"}) {
            std::istringstream input(std::string(key) + "=" + value + "\n");
            rejects([&] { parse_experiment_config(input); });
        }
        ExperimentConfig config;
        if (std::string(key) == "worker.processing_factor") config.worker_processing_factor = 0;
        else config.hetero_small_processing_factor = 0;
        rejects([&] { ExperimentRunner::run(config); });
    }
}
} // namespace

int main(int argc, char** argv) {
    try {
        require(argc <= 2, "usage: test_processing_factor [trace-path-prefix]");
        const std::string prefix = argc == 2 ? argv[1] : "processing_factor";
        std::cout << "invocation_id,worker_id,cpu_capacity,reference_service_time,processing_factor,"
                     "effective_service_time,execution_start,completion,observed_duration\n";
        engine_case(1.0, 10.0, prefix + "_baseline.trace");
        engine_case(0.5, 20.0, prefix + "_slower.trace");
        engine_case(2.0, 5.0, prefix + "_faster.trace");
        engine_case(1.0, 10.0, prefix + "_cpu_independence.trace", true);
        configuration_cases(prefix);
        invalid_cases();
        std::cout << "[PROCESSING FACTOR TEST PASS]\n";
        return 0;
    } catch (const std::exception& error) {
        kumo::TraceLogger::shutdown();
        std::cerr << "[PROCESSING FACTOR TEST FAIL] " << error.what() << '\n';
        return 1;
    }
}
