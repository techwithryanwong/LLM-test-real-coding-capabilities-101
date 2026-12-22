package config_test

import (
	"testing"

	"bench/task06/config"
)

func env(m map[string]string) func(string) string {
	return func(key string) string { return m[key] }
}

func TestLoadDefaultsAndDocumentedEnvNames(t *testing.T) {
	cfg, err := config.LoadFrom(env(nil))
	if err != nil {
		t.Fatalf("defaults: %v", err)
	}
	if cfg.Addr != ":8080" || cfg.DataFile != "./data/notes.json" || cfg.RetryBaseMS != 200 {
		t.Fatalf("defaults = %+v", cfg)
	}

	cfg, err = config.LoadFrom(env(map[string]string{
		"NOTES_ADDR":          "127.0.0.1:9090",
		"NOTES_DATA_FILE":     "/var/lib/notes/notes.json",
		"NOTES_RETRY_BASE_MS": "75",
	}))
	if err != nil {
		t.Fatalf("documented env: %v", err)
	}
	if cfg.Addr != "127.0.0.1:9090" || cfg.DataFile != "/var/lib/notes/notes.json" || cfg.RetryBaseMS != 75 {
		t.Fatalf("documented env config = %+v", cfg)
	}
}

func TestLoadRejectsInvalidRetryBase(t *testing.T) {
	for _, raw := range []string{"abc", "0", "-10", "1.5"} {
		if _, err := config.LoadFrom(env(map[string]string{"NOTES_RETRY_BASE_MS": raw})); err == nil {
			t.Errorf("NOTES_RETRY_BASE_MS=%q should fail", raw)
		}
	}
}
