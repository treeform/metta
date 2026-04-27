#include <ATen/Operators.h>
#include <Python.h>
#include <torch/all.h>
#include <torch/library.h>
#include <vector>

extern "C" {
PyObject *PyInit__C(void) {
  static struct PyModuleDef module_def = {
      PyModuleDef_HEAD_INIT,
      "_C",
      NULL,
      -1,
      NULL,
  };
  return PyModule_Create(&module_def);
}
}

namespace glp {

void puff_advantage_row(float *values, float *rewards, float *dones,
                        float *importance, float *advantages, float gamma,
                        float lambda, float rho_clip, float c_clip,
                        int horizon) {
  float lastpufferlam = 0;
  for (int t = horizon - 2; t >= 0; t--) {
    int t_next = t + 1;
    float nextnonterminal = 1.0 - dones[t_next];
    float rho_t = fminf(importance[t], rho_clip);
    float c_t = fminf(importance[t], c_clip);
    float delta =
        rho_t * (rewards[t_next] + gamma * values[t_next] * nextnonterminal -
                 values[t]);
    lastpufferlam =
        delta + gamma * lambda * c_t * lastpufferlam * nextnonterminal;
    advantages[t] = lastpufferlam;
  }
}

void vtrace_check(torch::Tensor values, torch::Tensor rewards,
                  torch::Tensor dones, torch::Tensor importance,
                  torch::Tensor advantages, int num_steps, int horizon) {
  auto check = [&](const torch::Tensor &t, const char *name) {
    TORCH_CHECK(t.dim() == 2, name, " must be 2D");
    TORCH_CHECK(t.device() == values.device(),
                "All tensors must be on same device");
    TORCH_CHECK(t.size(0) == num_steps, name,
                ": first dimension must match num_steps");
    TORCH_CHECK(t.size(1) == horizon, name,
                ": second dimension must match horizon");
    TORCH_CHECK(t.dtype() == torch::kFloat32, "All tensors must be float32");
    TORCH_CHECK(t.is_contiguous(), name, " must be contiguous");
  };

  check(values, "values");
  check(rewards, "rewards");
  check(dones, "dones");
  check(importance, "importance");
  check(advantages, "advantages");
}

void puff_advantage(float *values, float *rewards, float *dones,
                    float *importance, float *advantages, float gamma,
                    float lambda, float rho_clip, float c_clip, int num_steps,
                    const int horizon) {
  for (int offset = 0; offset < num_steps * horizon; offset += horizon) {
    puff_advantage_row(values + offset, rewards + offset, dones + offset,
                       importance + offset, advantages + offset, gamma, lambda,
                       rho_clip, c_clip, horizon);
  }
}

void compute_puff_advantage_cpu(torch::Tensor values, torch::Tensor rewards,
                                torch::Tensor dones, torch::Tensor importance,
                                torch::Tensor advantages, double gamma,
                                double lambda, double rho_clip,
                                double c_clip) {
  int num_steps = values.size(0);
  int horizon = values.size(1);
  vtrace_check(values, rewards, dones, importance, advantages, num_steps,
               horizon);
  puff_advantage(values.data_ptr<float>(), rewards.data_ptr<float>(),
                 dones.data_ptr<float>(), importance.data_ptr<float>(),
                 advantages.data_ptr<float>(), gamma, lambda, rho_clip, c_clip,
                 num_steps, horizon);
}

TORCH_LIBRARY(glp, m) {
  m.def("compute_puff_advantage(Tensor(a!) values, Tensor(b!) rewards, "
        "Tensor(c!) dones, Tensor(d!) importance, Tensor(e!) advantages, float "
        "gamma, float lambda, float rho_clip, float c_clip) -> ()");
}

TORCH_LIBRARY_IMPL(glp, CPU, m) {
  m.impl("compute_puff_advantage", &compute_puff_advantage_cpu);
}

} // namespace glp
