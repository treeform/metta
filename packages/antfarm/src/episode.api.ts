export namespace Episode {
  // Episode is a thin HTTP fan-out: it takes a game start URL plus per-player
  // start URLs and orchestrates the calls. No bindings needed at runtime.
  // eslint-disable-next-line @typescript-eslint/no-empty-object-type
  export type Env = {};
}
