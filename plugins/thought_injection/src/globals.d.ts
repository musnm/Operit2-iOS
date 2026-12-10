/**
 * Ambient declarations for the Operit tool package host.
 *
 * Mirrors the shared globals used by other packages in this repo. Only members
 * this package touches are declared, so a host signature change surfaces as a
 * compile error instead of a silent runtime mismatch.
 */

declare const PluginConfig: {
  /** Opens a named JSON config file scoped to this package. */
  use<T extends Record<string, unknown>>(name: string, defaults: T): Promise<T>;
  /** Waits until scheduled writes for one config object are durable. */
  flush(config: Record<string, unknown>): Promise<void>;
};

declare const ToolPkg: {
  ipc: {
    /** Subscribes to a package-local IPC channel. */
    on(channel: string, handler: (payload: unknown) => Promise<unknown>): void;
    /** Invokes a handler in the target runtime. */
    call<Req, Res>(
      channel: string,
      payload: Req,
      options?: { targetRuntime?: string },
    ): Promise<Res>;
  };
  /** Registers a Compose DSL page under a route. */
  registerUiRoute(definition: Record<string, unknown>): void;
  /** Adds a navigation entry pointing at a registered route. */
  registerNavigationEntry(definition: Record<string, unknown>): void;
};
