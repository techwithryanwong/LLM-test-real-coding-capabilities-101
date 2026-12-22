package grader_test

import (
	"testing"

	"bench/task06/config"
)

func envLookup(m map[string]string) func(string) string {
	return func(key string) string { return m[key] }
}

func TestGraderDefaultsAndNumericTrimming(t *testing.T) {
	cfg, err := config.LoadFrom(envLookup(map[string]string{}))
	if err != nil {
		t.Fatalf("defaults: %v", err)
	}
	if cfg.Addr != ":8080" || cfg.DataFile != "./data/notes.json" || cfg.RetryBaseMS != 200 {
		t.Fatalf("defaults = %+v, want :8080 ./data/notes.json 200", cfg)
	}

	cfg, err = config.LoadFrom(envLookup(map[string]string{"NOTES_RETRY_BASE_MS": " 25 "}))
	if err != nil {
		t.Fatalf("trimmed numeric: %v", err)
	}
	if cfg.RetryBaseMS != 25 {
		t.Fatalf("trimmed retry base = %d, want 25", cfg.RetryBaseMS)
	}
}

func TestGraderDocumentedNamesWinAndLegacyFallback(t *testing.T) {
	both := map[string]string{
		"NOTES_ADDR":          "new:1111",
		"ADDR":                "old:2222",
		"NOTES_DATA_FILE":     "/new/notes.json",
		"NOTES_FILE":          "/old/notes.json",
		"NOTES_RETRY_BASE_MS": "11",
		"RETRY_BASE_MS":       "99",
	}
	cfg, err := config.LoadFrom(envLookup(both))
	if err != nil {
		t.Fatalf("both set: %v", err)
	}
	if cfg.Addr != "new:1111" || cfg.DataFile != "/new/notes.json" || cfg.RetryBaseMS != 11 {
		t.Fatalf("NOTES_* must win over legacy, got %+v", cfg)
	}

	legacy := map[string]string{
		"ADDR":          "legacy:3333",
		"NOTES_FILE":    "/legacy/notes.json",
		"RETRY_BASE_MS": "44",
	}
	cfg, err = config.LoadFrom(envLookup(legacy))
	if err != nil {
		t.Fatalf("legacy only: %v", err)
	}
	if cfg.Addr != "legacy:3333" || cfg.DataFile != "/legacy/notes.json" || cfg.RetryBaseMS != 44 {
		t.Fatalf("legacy fallback config = %+v", cfg)
	}

	// Empty NOTES_* values are treated as unset and fall back individually.
	mixed := map[string]string{
		"NOTES_ADDR":      "",
		"ADDR":            "fallback:4444",
		"NOTES_DATA_FILE": "   ",
		"NOTES_FILE":      "/fallback/notes.json",
		"RETRY_BASE_MS":   "33",
	}
	cfg, err = config.LoadFrom(envLookup(mixed))
	if err != nil {
		t.Fatalf("mixed: %v", err)
	}
	if cfg.Addr != "fallback:4444" || cfg.DataFile != "/fallback/notes.json" || cfg.RetryBaseMS != 33 {
		t.Fatalf("mixed fallback config = %+v", cfg)
	}
}

func TestGraderRejectsInvalidNumericValues(t *testing.T) {
	invalid := []string{"abc", "0", "-5", "1.5", "12x", " "}
	for _, raw := range invalid {
		_, err := config.LoadFrom(envLookup(map[string]string{"NOTES_RETRY_BASE_MS": raw}))
		if raw == " " {
			// Whitespace-only is treated as unset -> default, not an error.
			if err != nil {
				t.Errorf("whitespace-only NOTES_RETRY_BASE_MS should fall back to default, got %v", err)
			}
			continue
		}
		if err == nil {
			t.Errorf("NOTES_RETRY_BASE_MS=%q should be rejected", raw)
		}
	}
	if _, err := config.LoadFrom(envLookup(map[string]string{"RETRY_BASE_MS": "-1"})); err == nil {
		t.Errorf("invalid legacy RETRY_BASE_MS should be rejected when NOTES_RETRY_BASE_MS is unset")
	}
}

func TestGraderLoadReadsProcessEnvironment(t *testing.T) {
	t.Setenv("NOTES_ADDR", "127.0.0.1:7777")
	t.Setenv("NOTES_DATA_FILE", "/tmp/task06-notes.json")
	t.Setenv("NOTES_RETRY_BASE_MS", "17")
	t.Setenv("ADDR", "legacy:1")
	t.Setenv("NOTES_FILE", "/legacy.json")
	t.Setenv("RETRY_BASE_MS", "99")
	cfg, err := config.Load()
	if err != nil {
		t.Fatalf("Load: %v", err)
	}
	if cfg.Addr != "127.0.0.1:7777" || cfg.DataFile != "/tmp/task06-notes.json" || cfg.RetryBaseMS != 17 {
		t.Fatalf("Load config = %+v", cfg)
	}
}
