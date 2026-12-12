#!/usr/bin/env python3
"""Harden the iOS browser module against uncaught WKWebView JS failures.

`runJavaScript` is unguarded in several places and the results of fire-and-forget
calls are never observed, so iOS reports
`PlatformException(FWFEvaluateJavaScriptError ...)` through the Zone.

Fixes in RuntimeBrowserOwner:
- one `_safeRunJavaScript` gate: skips disposed tabs, requires a ready main frame
  when asked, swallows only FWFEvaluateJavaScriptError, logs everything else;
- every raw `runJavaScript` call site routes through it;
- fire-and-forget calls get `.catchError` so nothing reaches the Zone;
- documentStart injection is deferred and retried on onPageFinished, because the
  iOS main frame often is not ready when onPageStarted fires;
- channel/documentStart registrations are wrapped so an early throw cannot abort
  tab configuration.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path.cwd()
OWNER = REPO / "apps/flutter/app/lib/core/host/browser/RuntimeBrowserOwner.dart"

MARK = "operit_browser_ios_safe_js"

OLD_IMPORT = "import 'package:flutter/material.dart';"
NEW_IMPORT = "import 'package:flutter/material.dart';\nimport 'package:flutter/services.dart';"

OLD_INJECT_FN = """  Future<void> _injectUserscripts(
    WorkspaceBrowserTabState tab,
    String url,
    WorkspaceUserscriptRunAt runAt,
  ) async {
    if (tab.isDisposed) {
      return;
    }
    if (!_supportsPageJavaScript(tab)) {
      return;
    }
    await stores.userscriptRuntime.injectForUrl(
      tab.controller,
      url,
      runAt: runAt,
    );
  }"""

NEW_INJECT_FN = """  /// URLs whose documentStart userscripts still need a post-load attempt.
  ///
  /// operit_browser_ios_safe_js: iOS fires onPageStarted before the main frame
  /// exists, so a documentStart injection there cannot run; retry on finish.
  final Set<String> _deferredDocumentStart = <String>{};

  /// Logs one browser async failure without letting it reach the Zone.
  void _logJsFailure(String tag, Object error, StackTrace stackTrace) {
    ClientLogger.w(
      'browser async failure ($tag)',
      tag: _logTag,
      error: error,
      stackTrace: stackTrace,
    );
  }

  /// Reports whether the tab can safely receive page-level JavaScript now.
  Future<bool> _isMainFrameReady(WorkspaceBrowserTabState tab) async {
    if (tab.isDisposed || !_supportsPageJavaScript(tab)) {
      return false;
    }
    try {
      final url = await tab.controller.currentUrl();
      return url != null && url.isNotEmpty && url != 'about:blank';
    } catch (error, stackTrace) {
      _logJsFailure('frameReady', error, stackTrace);
      return false;
    }
  }

  /// Runs page JavaScript with iOS-safe error handling.
  ///
  /// operit_browser_ios_safe_js
  ///
  /// `FWFEvaluateJavaScriptError` is the expected race when a frame detaches or
  /// navigates mid-call, so it is logged and swallowed. Any other failure is
  /// logged as well and never rethrown, because callers are UI/lifecycle hooks.
  Future<void> _safeRunJavaScript(
    WorkspaceBrowserTabState tab,
    String script, {
    String tag = 'js',
    bool requireFrameReady = false,
  }) async {
    if (tab.isDisposed || !_supportsPageJavaScript(tab)) {
      return;
    }
    if (requireFrameReady && !await _isMainFrameReady(tab)) {
      ClientLogger.v(
        'skip $tag before main frame ready tab=${tab.id}',
        tag: _logTag,
        verboseLevel: VerboseLevel.level2,
      );
      return;
    }
    if (tab.isDisposed || !_supportsPageJavaScript(tab)) {
      return;
    }
    try {
      await tab.controller.runJavaScript(script);
    } on PlatformException catch (error, stackTrace) {
      if (error.code == 'FWFEvaluateJavaScriptError') {
        ClientLogger.w(
          'evaluateJavaScript failed ($tag) tab=${tab.id}: ${error.message}',
          tag: _logTag,
          error: error,
          stackTrace: stackTrace,
        );
        return;
      }
      _logJsFailure(tag, error, stackTrace);
    } catch (error, stackTrace) {
      _logJsFailure(tag, error, stackTrace);
    }
  }

  /// Retries a documentStart injection once the finished page has a main frame.
  Future<void> _retryDeferredDocumentStart(
    WorkspaceBrowserTabState tab,
    String url,
  ) async {
    final key = '${tab.id}|$url';
    if (!_deferredDocumentStart.remove(key)) {
      return;
    }
    if (tab.isDisposed || !_supportsPageJavaScript(tab)) {
      return;
    }
    try {
      await _injectUserscripts(
        tab,
        url,
        WorkspaceUserscriptRunAt.documentStart,
      );
    } catch (error, stackTrace) {
      _logJsFailure('userscripts.documentStart.retry', error, stackTrace);
    }
  }

  Future<void> _injectUserscripts(
    WorkspaceBrowserTabState tab,
    String url,
    WorkspaceUserscriptRunAt runAt,
  ) async {
    if (tab.isDisposed) {
      return;
    }
    if (!_supportsPageJavaScript(tab)) {
      return;
    }
    if (runAt == WorkspaceUserscriptRunAt.documentStart &&
        !await _isMainFrameReady(tab)) {
      return;
    }
    try {
      await stores.userscriptRuntime.injectForUrl(
        tab.controller,
        url,
        runAt: runAt,
      );
    } on PlatformException catch (error, stackTrace) {
      if (error.code == 'FWFEvaluateJavaScriptError') {
        ClientLogger.w(
          'userscript evaluateJavaScript failed tab=${tab.id}',
          tag: _logTag,
          error: error,
          stackTrace: stackTrace,
        );
        return;
      }
      _logJsFailure('userscripts', error, stackTrace);
    } catch (error, stackTrace) {
      _logJsFailure('userscripts', error, stackTrace);
    }
  }"""

OLD_STOP = "      await tab.controller.runJavaScript('window.stop();');"
NEW_STOP = "      await _safeRunJavaScript(tab, 'window.stop();', tag: 'stop');"

OLD_DOWNLOADS_HOOK = "        runJavaScript: tab.controller.runJavaScript,"
NEW_DOWNLOADS_HOOK = """        runJavaScript: (script) =>
            _safeRunJavaScript(tab, script, tag: 'page-downloads'),"""

OLD_BLOB = """            await tab.controller.runJavaScript(
              'globalThis.__operitPageDownloads.start(${jsonEncode(logicalUrl)});',
            );"""
NEW_BLOB = """            await _safeRunJavaScript(
              tab,
              'globalThis.__operitPageDownloads.start(${jsonEncode(logicalUrl)});',
              tag: 'blob-download',
            );"""

OLD_CHROME = "    return tab.controller.runJavaScript(r'''"
NEW_CHROME = "    return _safeRunJavaScript(tab, r'''"

OLD_VIEWPORT = "    return tab.controller.runJavaScript(r'''"
NEW_VIEWPORT = "    return _safeRunJavaScript(tab, r'''"

OLD_PAGE_STARTED = """          if (_supportsPageJavaScript(tab)) {
            _injectUserscripts(
              tab,
              logicalUrl,
              WorkspaceUserscriptRunAt.documentStart,
            );
            unawaited(_installBrowserChromeHooks(tab));
          }"""
NEW_PAGE_STARTED = """          if (_supportsPageJavaScript(tab)) {
            _deferredDocumentStart.add('${tab.id}|$logicalUrl');
            unawaited(
              _injectUserscripts(
                tab,
                logicalUrl,
                WorkspaceUserscriptRunAt.documentStart,
              ).catchError((Object error, StackTrace stackTrace) {
                _logJsFailure('userscripts.documentStart', error, stackTrace);
              }),
            );
            unawaited(
              _installBrowserChromeHooks(tab).catchError((
                Object error,
                StackTrace stackTrace,
              ) {
                _logJsFailure('chromeHooks.documentStart', error, stackTrace);
              }),
            );
          }"""

OLD_FINISHED_DESKTOP = """          if (tab.desktopMode && _supportsPageJavaScript(tab)) {
            await _applyDesktopViewport(tab);
          }
          if (tab.isDisposed) {
            return;
          }
          if (_supportsPageJavaScript(tab)) {
            await _injectUserscripts(
              tab,
              logicalUrl,
              WorkspaceUserscriptRunAt.documentEnd,
            );
          }"""
NEW_FINISHED_DESKTOP = """          if (tab.desktopMode && _supportsPageJavaScript(tab)) {
            await _applyDesktopViewport(tab);
          }
          if (tab.isDisposed) {
            return;
          }
          if (_supportsPageJavaScript(tab)) {
            await _retryDeferredDocumentStart(tab, logicalUrl);
            await _installBrowserChromeHooks(tab);
            await _injectUserscripts(
              tab,
              logicalUrl,
              WorkspaceUserscriptRunAt.documentEnd,
            );
          }"""

OLD_ADD_DOC_START = """      await tab.controller.addDocumentStartJavaScript(
        runtimeBrowserPageDownloadScript,
      );"""
NEW_ADD_DOC_START = """      try {
        await tab.controller.addDocumentStartJavaScript(
          runtimeBrowserPageDownloadScript,
        );
      } catch (error, stackTrace) {
        _logJsFailure('addDocumentStartJavaScript', error, stackTrace);
      }"""

OLD_CHANNEL_START = """      tab.controller
        ..setOnConsoleMessage((message) {"""
NEW_CHANNEL_START = """      try {
      tab.controller
        ..setOnConsoleMessage((message) {"""

OLD_CHANNEL_END = """        ..addJavaScriptChannel(
          'OperitBrowserNetwork',
          onMessageReceived: (message) {
            _automation[tab.id]?.addNetworkRequest(message.message);
          },
        );"""
NEW_CHANNEL_END = """        ..addJavaScriptChannel(
          'OperitBrowserNetwork',
          onMessageReceived: (message) {
            _automation[tab.id]?.addNetworkRequest(message.message);
          },
        );
      } catch (error, stackTrace) {
        _logJsFailure('registerBrowserChannels', error, stackTrace);
      }"""


def main() -> int:
    if not OWNER.is_file():
        raise SystemExit(f"missing {OWNER}")
    source = OWNER.read_text()
    if MARK in source:
        print("browser safe-js overlay already applied")
        return 0

    for old, new in [
        (OLD_IMPORT, NEW_IMPORT),
        (OLD_INJECT_FN, NEW_INJECT_FN),
        (OLD_STOP, NEW_STOP),
        (OLD_DOWNLOADS_HOOK, NEW_DOWNLOADS_HOOK),
        (OLD_BLOB, NEW_BLOB),
        (OLD_CHROME, NEW_CHROME),
        (OLD_VIEWPORT, NEW_VIEWPORT),
        (OLD_PAGE_STARTED, NEW_PAGE_STARTED),
        (OLD_FINISHED_DESKTOP, NEW_FINISHED_DESKTOP),
        (OLD_ADD_DOC_START, NEW_ADD_DOC_START),
        (OLD_CHANNEL_START, NEW_CHANNEL_START),
        (OLD_CHANNEL_END, NEW_CHANNEL_END),
    ]:
        if old not in source:
            raise SystemExit(f"RuntimeBrowserOwner: pattern not found: {old[:70]!r}")
        source = source.replace(old, new, 1)
    OWNER.write_text(source)
    print("browser: safe runJavaScript gate, deferral and fire-and-forget guards")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())