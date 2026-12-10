/**
 * Ambient declarations for the Operit tool package host.
 *
 * The published v200 d.ts set does not expose these globals to a standalone
 * package build, so they are declared here with only the members this package
 * uses. Keeping them narrow means a host signature change shows up as a
 * compile error rather than a silent runtime mismatch.
 */

declare const Tools: {
  Net: {
    /** Performs one HTTP request through the host network stack. */
    http(options: Record<string, unknown>): Promise<unknown>;
  };
};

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
