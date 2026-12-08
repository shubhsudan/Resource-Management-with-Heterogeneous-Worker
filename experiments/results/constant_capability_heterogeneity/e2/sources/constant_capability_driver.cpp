// Stage 4 research-only observer (Stage 3 driver retained unchanged). Uses the production Engine, registry, workload and
// Scenario unchanged. Setup mirrors ExperimentRunner for the selected B1 case.
#include <chrono>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>

#include "core/experiment_runner.hpp"

namespace {
using namespace kumo;
void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}
void start_trace(const std::string& path) {
    TraceLogger::init(path);
    require(TraceLogger::enabled(), "cannot open trace");
    // Set only the observer's output precision, without modifying production.
    TraceLogger::log(std::setprecision(std::numeric_limits<double>::max_digits10));
}

#ifndef KUMO_STAGE3_REFERENCE
class RecordingWorkload final : public Workload {
public:
    RecordingWorkload(std::unique_ptr<Workload> inner, const std::string& path)
        : inner_(std::move(inner)), output_(path) {
        require(output_.good(), "cannot open workload record");
        output_ << std::setprecision(17)
                << "invocation_id,function_id,tenant_id,user_id,arrival_time,reference_service_time,batch_time,label\n";
    }
    bool has_more() const noexcept override { return inner_->has_more(); }
    std::vector<Invocation> next_batch(TimePoint now) override {
        auto batch = inner_->next_batch(now);
        for (const auto& invocation : batch) {
            output_ << invocation.id() << ',' << invocation.function_id() << ','
                    << invocation.tenant_id() << ',' << invocation.user_id() << ','
                    << invocation.arrival_time() << ',' << invocation.service_time() << ','
                    << now << ',' << invocation.label() << '\n';
        }
        require(output_.good(), "cannot write workload record");
        return batch; // The same invocation objects are submitted to the engine.
    }
private:
    std::unique_ptr<Workload> inner_;
    std::ofstream output_;
};

void run(const ExperimentConfig& cfg, const std::string& directory) {
    // Fail clearly if asked to extend beyond the explicitly supported design.
    require(cfg.workload_type == "poisson" && !cfg.prewarm_enabled,
            "driver supports only the selected non-prewarmed Poisson case");
    require(cfg.num_workers > 0 && cfg.num_workers % 2 == 0 && cfg.hetero_enabled &&
            cfg.hetero_small_frac == 0.5 && cfg.hetero_small_cpu_scale == 1.0 &&
            cfg.hetero_small_mem_scale == 1.0,
            "expected equal-sized processing classes with homogeneous capacity");
    require(cfg.attacker_enabled && cfg.attacker_cfg.attack_per_victim == 0.0,
            "expected the released B1 zero-intensity condition");
    require(cfg.sweep_seeds.empty() && cfg.sweep_schedulers.empty() &&
            cfg.sweep_attack_intensities.empty(), "the Python runner owns the matrix");
    cfg.validate_processing_factors();
    require(std::abs((cfg.worker_processing_factor + cfg.hetero_small_processing_factor) / 2.0 - 1.0) < 1e-12,
            "E2 requires a nominal mean processing factor of 1.0");

    PlatformState platform;
    auto add_function = [&](FunctionId id, TenantId tenant, const std::string& name) {
        FunctionProfile function;
        function.id = id;
        function.tenant = function.owner = tenant;
        function.name = name;
        function.resources = ResourceConfig{0.2, 64, 5};
        function.cold_start_time = 10.0;
        function.warm_start_time = 1.0;
        function.idle_timeout = cfg.idle_timeout;
        platform.add_function(function);
    };
    for (std::uint32_t tenant = 0; tenant < cfg.num_tenants; ++tenant)
        for (std::uint32_t k = 0; k < cfg.functions_per_tenant; ++k) {
            const FunctionId id = 1 + tenant * cfg.functions_per_tenant + k;
            add_function(id, 1 + tenant, "func-" + std::to_string(id));
        }
    // Preserve the existing runner's function-ID collision in this case study;
    // no attacker invocations are generated at intensity zero.
    add_function(cfg.attacker_cfg.attacker_function, cfg.attacker_cfg.attacker_tenant, "attacker-func");
    const ResourceConfig capacity{cfg.worker_cpu_cores, cfg.worker_memory_mb, cfg.worker_storage_mb};
    for (std::uint32_t worker = 0; worker < cfg.num_workers; ++worker)
        platform.add_worker(capacity, worker < cfg.num_workers / 2
            ? cfg.hetero_small_processing_factor : cfg.worker_processing_factor);

    auto& registry = SchedulerRegistry::instance();
    require(registry.has(cfg.scheduler_name), "scheduler not registered");
    Engine engine(std::move(platform), registry.create(cfg.scheduler_name, cfg.seed));
    engine.set_max_queue_len(cfg.worker_queue.max_queue_len);
    auto base = std::make_unique<PoissonWorkload>(cfg.num_tenants, cfg.total_invocations,
        cfg.batch_size, cfg.arrival_rate, 1, 1, cfg.seed + 1, cfg.functions_per_tenant);
    if (cfg.service_time.model == ServiceTimeModel::FIXED)
        base->set_service_time_fixed(cfg.service_time.fixed);
    else
        base->set_service_time_exponential(cfg.service_time.mean);
    // Exactly the production single-run wrapping semantics; intensity is zero.
    auto attack = cfg.attacker_cfg;
    if (attack.victims.empty()) attack.victims = {1};
    auto workload = std::make_unique<RecordingWorkload>(
        std::make_unique<AttackWorkload>(std::move(base), attack, cfg.seed + 2),
        directory + "/inputs.csv");
    start_trace(directory + "/events.trace");
    SingleWorkloadScenario scenario(std::move(engine), std::move(workload), cfg.time_step);
    scenario.run();
    TraceLogger::shutdown();
    const auto& finished = scenario.engine();
    const auto& metrics = finished.metrics();
    std::size_t max_queue = 0;
    for (const auto& item : finished.max_q_seen_) max_queue = std::max(max_queue, item.second);
    std::ofstream workers(directory + "/workers.csv");
    require(workers.good(), "cannot open worker record");
    workers << std::setprecision(17)
            << "worker_id,cpu_capacity,memory_mb,storage_mb,processing_factor,placed_invocations\n";
    for (auto id : finished.platform().workers()) {
        const auto& worker = finished.platform().worker_view(id);
        require(worker.active_invocations == 0 && std::abs(worker.used.cpu_cores) < 1e-8 &&
                worker.used.memory_mb == 0 && worker.used.storage_mb == 0,
                "worker resources not released after drain");
        const auto count = metrics.worker_invocations().find(id);
        workers << id << ',' << worker.capacity.cpu_cores << ',' << worker.capacity.memory_mb << ','
                << worker.capacity.storage_mb << ',' << worker.processing_factor << ','
                << (count == metrics.worker_invocations().end() ? 0 : count->second) << '\n';
    }
    std::ofstream summary(directory + "/engine.csv");
    require(summary.good(), "cannot open engine record");
    summary << std::setprecision(17)
            << "total_arrivals,dropped_invocations,failed_invocations,max_queue_length,engine_final_time\n"
            << metrics.arrivals_total() << ',' << metrics.drops_total() << ','
            << finished.num_failed_invocations() << ',' << max_queue << ',' << finished.now() << '\n';
}
#endif
} // namespace

int main(int argc, char** argv) {
    try {
        if (argc == 2 && std::string(argv[1]) == "--check-registry") {
            auto& registry = kumo::SchedulerRegistry::instance();
            for (const char* name : {"random", "spread", "helper", "openwhisk"}) {
                require(registry.has(name), "requested scheduler not registered");
                registry.create(name, 1);
                std::cout << name << '\n';
            }
            return 0;
        }
        require(argc == 3, "usage: driver config-file output-directory");
        auto cfg = kumo::load_experiment_config(argv[1]);
#ifdef KUMO_STAGE3_REFERENCE
        // Compile this branch against the unchanged d506d21 production sources.
        cfg.trace_enabled = true;
        cfg.trace_file = std::string(argv[2]) + "/events.trace";
        start_trace(cfg.trace_file);
        kumo::ExperimentRunner::run(cfg);
#else
        run(cfg, argv[2]);
#endif
        return 0;
    } catch (const std::exception& error) {
        kumo::TraceLogger::shutdown();
        std::cerr << error.what() << '\n';
        return 1;
    }
}
