package db

import (
	"fmt"

	"gorm.io/gorm"
)

// Force marks the database migration version and clears the dirty state.
func Force(db *gorm.DB, version int) error {
	sqlDB, err := db.DB()
	if err != nil {
		return fmt.Errorf("db: getting underlying sql.DB: %w", err)
	}

	m, err := migrator(sqlDB)
	if err != nil {
		return err
	}

	if err := m.Force(version); err != nil {
		return fmt.Errorf("db: forcing migration version %d: %w", version, err)
	}
	return nil
}
