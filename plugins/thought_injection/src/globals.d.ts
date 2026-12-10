/**
 * Ambient declarations for the Operit tool package host.
 *
 * Shaped after the runtime API that the installed packages actually use: the
 * entry module is CommonJS, tools are plain functions exported through
 * `module.exports`, and UI screens are registered by file path.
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
  /** Registers a Compose DSL screen and its toolbox entry in one call. */
  registerToolboxUiModule(definition: {
    id: string;
    runtime: string;
    /** Path to the screen module, relative to the package root. */
    screen: string;
    title: { zh: string; en: string };
  }): void;
};
