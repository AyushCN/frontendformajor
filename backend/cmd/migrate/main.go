package main

import (
	"fmt"
	"os"
	"strconv"

	"github.com/api-sandbox-links/backend/internal/config"
	"github.com/api-sandbox-links/backend/internal/db"
)

func usage() {
	fmt.Fprintf(os.Stderr, "Usage: go run ./cmd/migrate [up | force <version>]\n")
	os.Exit(1)
}

func main() {
	cmd := "up"
	var forceVer int

	if len(os.Args) > 1 {
		cmd = os.Args[1]
	}

	if cmd == "force" {
		if len(os.Args) < 3 {
			usage()
		}
		v, err := strconv.Atoi(os.Args[2])
		if err != nil {
			fmt.Fprintf(os.Stderr, "migrate: invalid version number %q: %v\n", os.Args[2], err)
			os.Exit(1)
		}
		forceVer = v
	} else if cmd != "up" {
		usage()
	}

	cfg, err := config.Load()
	if err != nil {
		fmt.Fprintf(os.Stderr, "migrate: loading config: %v\n", err)
		os.Exit(1)
	}

	dbh, err := db.Open(cfg.DatabaseURL)
	if err != nil {
		fmt.Fprintf(os.Stderr, "migrate: connecting to database (%s): %v\n", cfg.DatabaseURL, err)
		os.Exit(1)
	}

	if cmd == "force" {
		if err := db.Force(dbh, forceVer); err != nil {
			fmt.Fprintf(os.Stderr, "migrate: forcing version %d: %v\n", forceVer, err)
			os.Exit(1)
		}
		fmt.Printf("Database version forced to %d (dirty state cleared).\n", forceVer)
		return
	}

	if err := db.Migrate(dbh); err != nil {
		fmt.Fprintf(os.Stderr, "migrate: applying migrations: %v\n", err)
		os.Exit(1)
	}

	fmt.Println("Migrations applied successfully.")
}
