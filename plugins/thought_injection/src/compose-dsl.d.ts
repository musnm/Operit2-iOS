/**
 * Minimal stand-in for the host's Compose DSL types.
 *
 * The real declaration lives in the Operit2 source tree and is only resolvable
 * when the package is compiled inside that tree. This shim lets the package
 * build standalone; the members listed here are exactly the ones the settings
 * screen touches, shaped after the installed packages' UI modules.
 */

export type ComposeNode = Record<string, unknown>;

/** Result shape returned by ctx.callTool. */
export interface ToolResult {
  success: boolean;
  data?: Record<string, any>;
  message?: string;
}

export interface ComposeDslContext {
  UI: Record<string, (...args: any[]) => any>;
  MaterialTheme: {
    colorScheme: Record<string, string>;
  };
  /** Returns [value, setValue]; the setter takes a value, never an updater. */
  useState<T>(key: string, initial: T): [T, (value: T) => void];
  /** A ref that survives re-renders; used to run onLoad work exactly once. */
  useRef<T>(key: string, initial: T): { current: T };
  /** Invokes a tool by "<packageName>:<toolName>" and resolves to its result. */
  callTool(name: string, params?: Record<string, unknown>): Promise<ToolResult>;
}
