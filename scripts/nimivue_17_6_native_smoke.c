/* Report-only native runtime fixture harness. No actual user data or network access. */
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); exit(1); } } while (0)
#define FN(ret, name, args) ret (*name) args = (ret (*) args) dlsym(lib, #name); CHECK(name != NULL)
struct archive;
struct archive_entry;
typedef struct sqlite3 sqlite3;
static const char payload[] = "Nimivue benign archive compatibility fixture\n";

static void path(char *out, size_t n, const char *root, const char *name) {
    int len = snprintf(out, n, "%s/%s", root, name);
    CHECK(len > 0 && (size_t)len < n);
}

static void archive_smoke(void *lib, const char *dir, int create) {
    FN(struct archive *, archive_write_new, (void));
    FN(int, archive_write_set_format_pax_restricted, (struct archive *));
    FN(int, archive_write_set_format_zip, (struct archive *));
    FN(int, archive_write_add_filter_gzip, (struct archive *));
    FN(int, archive_write_add_filter_none, (struct archive *));
    FN(int, archive_write_open_filename, (struct archive *, const char *));
    FN(struct archive_entry *, archive_entry_new, (void));
    FN(void, archive_entry_set_pathname, (struct archive_entry *, const char *));
    FN(void, archive_entry_set_size, (struct archive_entry *, int64_t));
    FN(void, archive_entry_set_filetype, (struct archive_entry *, unsigned int));
    FN(void, archive_entry_set_perm, (struct archive_entry *, mode_t));
    FN(int, archive_write_header, (struct archive *, struct archive_entry *));
    FN(ssize_t, archive_write_data, (struct archive *, const void *, size_t));
    FN(void, archive_entry_free, (struct archive_entry *));
    FN(int, archive_write_close, (struct archive *));
    FN(int, archive_write_free, (struct archive *));
    FN(struct archive *, archive_read_new, (void));
    FN(int, archive_read_support_filter_none, (struct archive *));
    FN(int, archive_read_support_filter_gzip, (struct archive *));
    FN(int, archive_read_support_format_tar, (struct archive *));
    FN(int, archive_read_support_format_zip, (struct archive *));
    FN(int, archive_read_open_filename, (struct archive *, const char *, size_t));
    FN(int, archive_read_next_header, (struct archive *, struct archive_entry **));
    FN(const char *, archive_entry_pathname, (struct archive_entry *));
    FN(int64_t, archive_entry_size, (struct archive_entry *));
    FN(ssize_t, archive_read_data, (struct archive *, void *, size_t));
    FN(int, archive_read_free, (struct archive *));
    FN(int, archive_version_number, (void));
    printf("ARCHIVE_VERSION=%d\n", archive_version_number());
    for (int zip = 0; zip <= 1; ++zip) {
        char file[1024];
        path(file, sizeof(file), dir, zip ? "sample.zip" : "sample.tar.gz");
        if (create) {
            struct archive *a = archive_write_new();
            CHECK(a);
            CHECK((zip ? archive_write_set_format_zip(a) : archive_write_set_format_pax_restricted(a)) == 0);
            CHECK((zip ? archive_write_add_filter_none(a) : archive_write_add_filter_gzip(a)) == 0);
            CHECK(archive_write_open_filename(a, file) == 0);
            struct archive_entry *e = archive_entry_new();
            CHECK(e);
            archive_entry_set_pathname(e, "fixture.txt");
            archive_entry_set_size(e, (int64_t)(sizeof(payload)-1));
            archive_entry_set_filetype(e, S_IFREG);
            archive_entry_set_perm(e, 0644);
            CHECK(archive_write_header(a,e) == 0);
            CHECK(archive_write_data(a,payload,sizeof(payload)-1) == (ssize_t)(sizeof(payload)-1));
            archive_entry_free(e);
            CHECK(archive_write_close(a) == 0);
            CHECK(archive_write_free(a) == 0);
        }
        struct archive *r=archive_read_new();
        CHECK(r);
        CHECK(archive_read_support_filter_none(r) == 0);
        CHECK(archive_read_support_filter_gzip(r) == 0);
        CHECK(archive_read_support_format_tar(r) == 0);
        CHECK(archive_read_support_format_zip(r) == 0);
        CHECK(archive_read_open_filename(r,file,10240) == 0);
        struct archive_entry *entry=NULL;
        CHECK(archive_read_next_header(r,&entry) == 0 && entry);
        CHECK(strcmp(archive_entry_pathname(entry),"fixture.txt") == 0);
        CHECK(archive_entry_size(entry) == (int64_t)(sizeof(payload)-1));
        char buf[sizeof(payload)] = {0};
        size_t pos=0;
        while (pos < sizeof(payload)-1) {
            ssize_t n=archive_read_data(r,buf+pos,sizeof(payload)-1-pos);
            CHECK(n>0);
            pos+=(size_t)n;
        }
        CHECK(memcmp(buf,payload,sizeof(payload)-1)==0);
        CHECK(archive_read_data(r,buf,1)==0);
        CHECK(archive_read_next_header(r,&entry)==1); /* ARCHIVE_EOF */
        CHECK(archive_read_free(r)==0);
        printf("PASS archive %s content\n",zip?"ZIP":"TAR+gzip");
    }
}

struct scalar { char value[256]; int rows; };
static int scalar_cb(void *arg,int count,char **values,char **names) {
    (void)names;
    struct scalar *s=arg;
    if (count!=1 || !values[0] || strlen(values[0])>=sizeof(s->value)) return 1;
    snprintf(s->value,sizeof(s->value),"%s",values[0]);
    s->rows++;
    return 0;
}
typedef int (*exec_fn)(sqlite3 *,const char *,int (*)(void *,int,char **,char **),void *,char **);
static void sql(exec_fn run,sqlite3 *db,const char *stmt) {
    CHECK(run(db,stmt,NULL,NULL,NULL)==0);
}
static void expect(exec_fn run,sqlite3 *db,const char *stmt,const char *value) {
    struct scalar s={{0},0};
    CHECK(run(db,stmt,scalar_cb,&s,NULL)==0);
    CHECK(s.rows==1 && strcmp(s.value,value)==0);
}

static void sqlite_smoke(void *lib,const char *dir,int create) {
    FN(const char *, sqlite3_libversion, (void));
    FN(int, sqlite3_open_v2, (const char *, sqlite3 **, int, const char *));
    FN(int, sqlite3_close, (sqlite3 *));
    FN(int, sqlite3_exec, (sqlite3 *,const char *,int (*)(void *,int,char **,char **),void *,char **));
    CHECK(strcmp(sqlite3_libversion(),"3.45.0")==0);
    printf("SQLITE_VERSION=%s\n",sqlite3_libversion());
    char file[1024];
    path(file,sizeof(file),dir,"state.db");
    sqlite3 *db=NULL;
    CHECK(sqlite3_open_v2(file,&db,create?6:2,NULL)==0);
    if(create) {
        expect(sqlite3_exec,db,"PRAGMA journal_mode=WAL","wal");
        sql(sqlite3_exec,db,"BEGIN; CREATE TABLE items(id INTEGER PRIMARY KEY,title TEXT NOT NULL); "
            "INSERT INTO items VALUES(1,'fixture-one'),(2,'fixture-two'); "
            "CREATE VIRTUAL TABLE search USING fts5(title); INSERT INTO search VALUES('archive fixture'); "
            "PRAGMA user_version=1; COMMIT;");
        sql(sqlite3_exec,db,"BEGIN; DELETE FROM items; ROLLBACK;");
        sql(sqlite3_exec,db,"PRAGMA wal_checkpoint(TRUNCATE)");
        CHECK(sqlite3_close(db)==0);
        db=NULL;
        CHECK(sqlite3_open_v2(file,&db,2,NULL)==0);
    }
    expect(sqlite3_exec,db,"PRAGMA integrity_check","ok");
    expect(sqlite3_exec,db,"PRAGMA user_version","1");
    expect(sqlite3_exec,db,"SELECT count(*) FROM items","2");
    expect(sqlite3_exec,db,"SELECT title FROM items WHERE id=2","fixture-two");
    expect(sqlite3_exec,db,"SELECT count(*) FROM search WHERE search MATCH 'archive'","1");
    expect(sqlite3_exec,db,"SELECT json_extract('{\"key\":7}','$.key')","7");
    /* Exercise a harmless schema change on a copied fixture, preserving existing rows. */
    if(!create) {
        sql(sqlite3_exec,db,"BEGIN; ALTER TABLE items ADD COLUMN watched INTEGER DEFAULT 0; PRAGMA user_version=2; COMMIT;");
        expect(sqlite3_exec,db,"SELECT sum(watched) FROM items","0");
        expect(sqlite3_exec,db,"SELECT title FROM items WHERE id=2","fixture-two");
        expect(sqlite3_exec,db,"PRAGMA user_version","2");
        sql(sqlite3_exec,db,"PRAGMA wal_checkpoint(TRUNCATE)");
        CHECK(sqlite3_close(db)==0);
        db=NULL;
        CHECK(sqlite3_open_v2(file,&db,2,NULL)==0);
        expect(sqlite3_exec,db,"PRAGMA integrity_check","ok");
        expect(sqlite3_exec,db,"PRAGMA user_version","2");
        expect(sqlite3_exec,db,"SELECT count(*) FROM items","2");
    }
    CHECK(sqlite3_close(db)==0);
    puts("PASS SQLite transaction, rollback, FTS5, JSON, reopen and data");
}

int main(int argc,char **argv) {
    CHECK(argc==4 && (strcmp(argv[3],"create")==0 || strcmp(argv[3],"read")==0));
    int create=strcmp(argv[3],"create")==0;
    char file[1024];
    path(file,sizeof(file),argv[1],"libarchive-jni.so");
    void *archive=dlopen(file,RTLD_NOW|RTLD_LOCAL);
    if(!archive) fprintf(stderr,"Archive load: %s\n",dlerror());
    CHECK(archive);
    path(file,sizeof(file),argv[1],"libsqlite3x.so");
    void *sqlite=dlopen(file,RTLD_NOW|RTLD_LOCAL);
    if(!sqlite) fprintf(stderr,"SQLite load: %s\n",dlerror());
    CHECK(sqlite);
    archive_smoke(archive,argv[2],create);
    sqlite_smoke(sqlite,argv[2],create);
    puts(create?"PASS fixture creation and reopening":"PASS cross-read and schema migration with retained rows");
    return 0;
}
