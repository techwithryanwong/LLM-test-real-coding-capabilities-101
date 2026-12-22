package main

import (
	"log"
	"net/http"
	"os"

	"bench/task04/app"
)

func main() {
	addr := ":" + envOr("PORT", "8080")
	dataFile := envOr("DATA_FILE", "./data/favorites.json")
	a, err := app.New(dataFile)
	if err != nil {
		log.Fatalf("init app: %v", err)
	}
	log.Printf("catalog service listening on %s (data file: %s)", addr, dataFile)
	log.Fatal(http.ListenAndServe(addr, a.Handler()))
}

func envOr(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}
