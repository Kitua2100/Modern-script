package store

import (
	"context"
	"database/sql"
	"embed"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"

	_ "modernc.org/sqlite"
)

//go:embed migrations/*.sql
var migrationFS embed.FS

type Store struct { DB *sql.DB }

func Open(path string) (*Store,error) {
	if path=="" { return nil,fmt.Errorf("database path is required") }
	if path!=":memory:" {
		dir:=filepath.Dir(path)
		if err:=os.MkdirAll(dir,0700);err!=nil{return nil,fmt.Errorf("create database directory: %w",err)}
		if dir!="." { if err:=os.Chmod(dir,0700);err!=nil{return nil,fmt.Errorf("secure database directory: %w",err)} }
		if info,err:=os.Lstat(path);err==nil&&info.Mode()&os.ModeSymlink!=0{return nil,fmt.Errorf("database path must not be a symlink")}else if err!=nil&&!os.IsNotExist(err){return nil,err}
	}
	dsn:=path
	if path!=":memory:" { dsn+="?_pragma=busy_timeout(5000)&_pragma=journal_mode(WAL)&_pragma=foreign_keys(1)&_pragma=synchronous(FULL)" } else { dsn+="?_pragma=foreign_keys(1)" }
	db,err:=sql.Open("sqlite",dsn);if err!=nil{return nil,err}
	db.SetMaxOpenConns(1)
	if err=db.Ping();err!=nil{_ = db.Close();return nil,err}
	if path!=":memory:" { if err=os.Chmod(path,0600);err!=nil{_ = db.Close();return nil,fmt.Errorf("secure database file: %w",err)} }
	s:=&Store{DB:db}
	if err=s.Migrate(context.Background());err!=nil{_ = db.Close();return nil,err}
	return s,nil
}
func(s *Store)Close()error{return s.DB.Close()}
func(s *Store)Migrate(ctx context.Context)error {
	if _,err:=s.DB.ExecContext(ctx,`CREATE TABLE IF NOT EXISTS schema_migrations(version TEXT PRIMARY KEY,applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)`);err!=nil{return err}
	entries,err:=migrationFS.ReadDir("migrations");if err!=nil{return err}
	var names []string
	for _,entry:=range entries{if !entry.IsDir()&&strings.HasSuffix(entry.Name(),".sql"){names=append(names,entry.Name())}}
	sort.Strings(names)
	for _,name:=range names{
		var count int
		if err=s.DB.QueryRowContext(ctx,"SELECT count(*) FROM schema_migrations WHERE version=?",name).Scan(&count);err!=nil{return err}
		if count>0{continue}
		body,err:=migrationFS.ReadFile("migrations/"+name);if err!=nil{return err}
		tx,err:=s.DB.BeginTx(ctx,nil);if err!=nil{return err}
		if _,err=tx.ExecContext(ctx,string(body));err==nil{_,err=tx.ExecContext(ctx,"INSERT INTO schema_migrations(version) VALUES(?)",name)}
		if err!=nil{_ = tx.Rollback();return fmt.Errorf("migration %s: %w",name,err)}
		if err=tx.Commit();err!=nil{return err}
	}
	return nil
}
