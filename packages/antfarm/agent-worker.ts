import { Bindings, Worker, type WorkerProps } from "alchemy/cloudflare";

type BindingsMismatch<Env, Runtime> = [
  "Bindings do not produce the required Env",
  { required: Env; got: Runtime },
];

/**
 * Wraps alchemy's Worker() with a compile-time check that the supplied
 * bindings produce the Env shape declared by the Worker's class. The guard
 * appears as an extra phantom argument that becomes a tuple type error if
 * the bindings don't satisfy the expected Env.
 */
export function agentWorker<Env>() {
  return async function <const B extends Bindings>(
    id: string,
    props: WorkerProps<B, any>,
    ..._guard: Bindings.Runtime<B> extends Env ? [] : [BindingsMismatch<Env, Bindings.Runtime<B>>]
  ) {
    return Worker(id, props);
  };
}
