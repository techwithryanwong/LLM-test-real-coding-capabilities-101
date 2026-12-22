package main

import (
	"fmt"
	"log"

	"bench/task06/config"
)

func main() {
	cfg, err := config.Load()
	if err != nil {
		log.Fatalf("configuration error: %v", err)
	}
	fmt.Printf("notes service would listen on %s, data file %s, retry base %dms\n",
		cfg.Addr, cfg.DataFile, cfg.RetryBaseMS)
}
