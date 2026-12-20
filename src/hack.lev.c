/* Copyright (c) Stichting Mathematisch Centrum, Amsterdam, 1985. */
/* hack.lev.c - version 1.0.3 */
/* $FreeBSD$ */

/*
 * Level save/load system for 1984 Hack - dungeon persistence
 * Original 1984 source: docs/historical/original-source/hack.lev.c
 *
 * Key modernizations: ANSI C function signatures
 */

#include "hack.h"
/* def.mkroom.h already included via hack.h */

#include <errno.h> /* Modern: bwrite() */
#include <unistd.h>
extern struct monst *restmonchn(int fd);
extern struct obj *restobjchn(int fd);
extern struct obj *billobjs;
extern char SAVEF[];
extern char nul[];

#ifndef NOWORM
#include "def.wseg.h"
extern long wgrowtime[32];
#endif /* NOWORM */

boolean level_exists[MAXLEVEL + 1];
/* Modern: a level file holds a list too long for a save, see rh_note_level() */
boolean level_toolong[MAXLEVEL + 1];

/* Original 1984: void savelev(int fd, xchar lev) */
void savelev(
    int fd,
    unsigned char lev) /* MODERN: unsigned to prevent buffer underflow */
{
#ifndef NOWORM
  struct wseg *wtmp, *wtmp2;
  int tmp;
#endif /* NOWORM */

  if (fd < 0)
    panic("Save on bad file!"); /* impossible */
  /* Note: lev is unsigned char, so >= 0 check is redundant */
  if (lev <= MAXLEVEL)
    level_exists[lev] = TRUE;
  rh_note_level(lev); /* Modern: before the lists are written and freed */

  bwrite(fd, (char *)&hackpid, sizeof(hackpid));
  bwrite(fd, (char *)&lev, sizeof(lev));
  bwrite(fd, (char *)levl, sizeof(levl));
  bwrite(fd, (char *)&moves, sizeof(long));
  bwrite(fd, (char *)&xupstair, sizeof(xupstair));
  bwrite(fd, (char *)&yupstair, sizeof(yupstair));
  bwrite(fd, (char *)&xdnstair, sizeof(xdnstair));
  bwrite(fd, (char *)&ydnstair, sizeof(ydnstair));
  savemonchn(fd, fmon);
  savegoldchn(fd, fgold);
  savetrapchn(fd, ftrap);
  saveobjchn(fd, fobj);
  saveobjchn(fd, billobjs);
  billobjs = 0;
  save_engravings(fd);
#ifndef QUEST
  bwrite(fd, (char *)rooms, sizeof(rooms));
  bwrite(fd, (char *)doors, sizeof(doors));
#endif /* QUEST */
  fgold = 0;
  ftrap = 0;
  fmon = 0;
  fobj = 0;
#ifndef NOWORM
  bwrite(fd, (char *)wsegs, sizeof(wsegs));
  for (tmp = 1; tmp < 32; tmp++) {
    for (wtmp = wsegs[tmp]; wtmp; wtmp = wtmp2) {
      wtmp2 = wtmp->nseg;
      bwrite(fd, (char *)wtmp, sizeof(struct wseg));
      /* MODERN: free each segment once written; the original cleared
       * wsegs[] without freeing, leaking every worm segment on each level
       * save.  Plain free(), not remseg(): a save must not redraw. */
      free((char *)wtmp);
    }
    wsegs[tmp] = 0;
    wheads[tmp] = 0;
  }
  bwrite(fd, (char *)wgrowtime, sizeof(wgrowtime));
#endif /* NOWORM */
}

static void freeobjchn(struct obj *otmp) {
  struct obj *otmp2;

  for (; otmp; otmp = otmp2) {
    otmp2 = otmp->nobj;
    free((char *)otmp);
  }
}

/**
 * MODERN ADDITION (2025): Free the current level's chains without writing
 * them (savelev() frees as it writes).
 *
 * WHY: dorecover() reads the current level once only to reach the data that
 * follows it in the save file, then rewinds and reads it again.  getlev()
 * overwrites fmon, fobj, fgold, ftrap, billobjs, head_engr and the worm
 * segments without freeing them, so the first copy leaked on every restore.
 * Same in the original 1985 code.
 */
void freelev(void) {
  struct monst *mtmp, *mtmp2;
  struct gold *gold, *gold2;
  struct trap *trap, *trap2;
#ifndef NOWORM
  struct wseg *wtmp, *wtmp2;
  int tmp;
#endif /* NOWORM */

  for (mtmp = fmon; mtmp; mtmp = mtmp2) {
    mtmp2 = mtmp->nmon;
    freeobjchn(mtmp->minvent);
    free((char *)mtmp);
  }
  fmon = 0;
  for (gold = fgold; gold; gold = gold2) {
    gold2 = gold->ngold;
    free((char *)gold);
  }
  fgold = 0;
  for (trap = ftrap; trap; trap = trap2) {
    trap2 = trap->ntrap;
    free((char *)trap);
  }
  ftrap = 0;
  freeobjchn(fobj);
  fobj = 0;
  freeobjchn(billobjs);
  billobjs = 0;
  cleanup_all_engravings();
#ifndef NOWORM
  for (tmp = 1; tmp < 32; tmp++) {
    for (wtmp = wsegs[tmp]; wtmp; wtmp = wtmp2) {
      wtmp2 = wtmp->nseg;
      free((char *)wtmp);
    }
    wsegs[tmp] = wheads[tmp] = 0;
  }
#endif /* NOWORM */
  setgd(); /* fmon is empty: clears the vault guard pointer */
}

void bwrite(int fd, const void *loc, unsigned num) {
  const char *p = (const char *)loc; /* Modern: see below */
  size_t left = num;
  ssize_t n;

  /* Original 1984:
   *   if(write(fd, loc, (int) num) != num)
   *     panic("cannot write %u bytes to file #%d", num, fd);
   * Modern: finish short writes and writes interrupted by a signal (a
   * hangup held during a slow save, see rh_hold_hangups()), and while
   * dosave0() writes, record a failure (e.g. a full disk) instead of
   * panicking: the panic ended the game on half-freed state. dosave0()
   * checks rh_save_werr when it has finished writing. */
  if (rh_save_writing && rh_save_werr)
    return; /* the save has failed already */
  while (left > 0) {
    n = write(fd, p, left);
    if (n < 0 && errno == EINTR)
      continue;
    if (n <= 0)
      break;
    p += n;
    left -= (size_t)n;
  }
  if (left > 0) {
    if (rh_save_writing) {
      rh_save_werr = (n < 0 && errno) ? errno : ENOSPC;
      return;
    }
    panic("cannot write %u bytes to file #%d", num, fd);
  }
  if (rh_sum_on) /* Modern: v3 payload length and CRC, see rh_begin_file() */
    rh_sum_add(loc, num);
}

void saveobjchn(int fd, struct obj *otmp) {
  struct obj *otmp2;
  unsigned xl;
  int minusone = -1;

  while (otmp) {
    otmp2 = otmp->nobj;
    xl = otmp->onamelth;
    bwrite(fd, (char *)&xl, sizeof(int));
    bwrite(fd, (char *)otmp, xl + sizeof(struct obj));
    free((char *)otmp);
    otmp = otmp2;
  }
  bwrite(fd, (char *)&minusone, sizeof(int));
}

void savemonchn(int fd, struct monst *mtmp) {
  struct monst *mtmp2;
  unsigned xl;
  int minusone = -1;
  unsigned char idb[4];
  unsigned id;

  /* Original 1984: the raw address of mons[0], see restmonchn():
   *   struct permonst *monbegin = &mons[0];
   *
   *   bwrite(fd, (char *)&monbegin, sizeof(monbegin));
   */

  while (mtmp) {
    mtmp2 = mtmp->nmon;
    xl = mtmp->mxlth + mtmp->mnamelth;
    bwrite(fd, (char *)&xl, sizeof(int));
    /* Modern: write the monster type as a stable ID (big-endian u32) and
     * no raw pointer; the monster is freed below, so data can be cleared. */
    id = rh_mon_id(mtmp->data);
    if (id == 0xFFFFFFFFU)
      impossible("savemonchn: unknown monster type", 0, 0);
    idb[0] = (unsigned char)(id >> 24);
    idb[1] = (unsigned char)(id >> 16);
    idb[2] = (unsigned char)(id >> 8);
    idb[3] = (unsigned char)id;
    bwrite(fd, idb, sizeof idb);
    mtmp->data = 0;
    bwrite(fd, (char *)mtmp, xl + sizeof(struct monst));
    if (mtmp->minvent)
      saveobjchn(fd, mtmp->minvent);
    free((char *)mtmp);
    mtmp = mtmp2;
  }
  bwrite(fd, (char *)&minusone, sizeof(int));
}

void savegoldchn(int fd, struct gold *gold) {
  struct gold *gold2;
  while (gold) {
    gold2 = gold->ngold;
    bwrite(fd, (char *)gold, sizeof(struct gold));
    free((char *)gold);
    gold = gold2;
  }
  bwrite(fd, nul, sizeof(struct gold));
}

void savetrapchn(int fd, struct trap *trap) {
  struct trap *trap2;
  while (trap) {
    trap2 = trap->ntrap;
    bwrite(fd, (char *)trap, sizeof(struct trap));
    free((char *)trap);
    trap = trap2;
  }
  bwrite(fd, nul, sizeof(struct trap));
}

void getlev(int fd, int pid, xchar lev) {
  struct gold *gold;
  struct trap *trap;
#ifndef NOWORM
  struct wseg *wtmp;
#endif /* NOWORM */
  int tmp;
  long omoves;
  int hpid;
  xchar dlvl;

  /* First some sanity checks */
  mread(fd, (char *)&hpid, sizeof(hpid));
  mread(fd, (char *)&dlvl, sizeof(dlvl));
  if ((pid && pid != hpid) || (lev && dlvl != lev)) {
    if (restoring) /* Modern: keep the save, see restore_failed() */
      restore_failed("a level does not match");
    pline("Strange, this map is not as I remember it.");
    pline("Somebody is trying some trickery here ...");
    pline("This game is void ...");
    done("tricked");
  }

  fgold = 0;
  ftrap = 0;
  mread(fd, (char *)levl, sizeof(levl));
  mread(fd, (char *)&omoves, sizeof(omoves));
  mread(fd, (char *)&xupstair, sizeof(xupstair));
  mread(fd, (char *)&yupstair, sizeof(yupstair));
  mread(fd, (char *)&xdnstair, sizeof(xdnstair));
  mread(fd, (char *)&ydnstair, sizeof(ydnstair));

  fmon = restmonchn(fd);

  /* regenerate animals while on another level */
  {
    long tmoves = (moves > omoves) ? moves - omoves : 0;
    struct monst *mtmp, *mtmp2;

    for (mtmp = fmon; mtmp; mtmp = mtmp2) {
      long newhp; /* tmoves may be very large */

      mtmp2 = mtmp->nmon;
      if (index(genocided, mtmp->data->mlet)) {
        mondead(mtmp);
        continue;
      }

      if (mtmp->mtame && tmoves > 250) {
        mtmp->mtame = 0;
        mtmp->mpeaceful = 0;
      }

      newhp =
          mtmp->mhp + (index(MREGEN, mtmp->data->mlet) ? tmoves : tmoves / 20);
      if (newhp > mtmp->mhpmax)
        mtmp->mhp = mtmp->mhpmax;
      else
        mtmp->mhp = (schar)newhp; /* MODERN: cast to schar */
    }
  }

  setgd();
  gold = newgold();
  mread(fd, (char *)gold, sizeof(struct gold));
  while (gold->gx) {
    gold->ngold = fgold;
    fgold = gold;
    gold = newgold();
    mread(fd, (char *)gold, sizeof(struct gold));
  }
  free((char *)gold);
  trap = newtrap();
  mread(fd, (char *)trap, sizeof(struct trap));
  while (trap->tx) {
    trap->ntrap = ftrap;
    ftrap = trap;
    trap = newtrap();
    mread(fd, (char *)trap, sizeof(struct trap));
  }
  free((char *)trap);
  fobj = restobjchn(fd);
  billobjs = restobjchn(fd);
  rest_engravings(fd);
#ifndef QUEST
  mread(fd, (char *)rooms, sizeof(rooms));
  mread(fd, (char *)doors, sizeof(doors));
#endif /* QUEST */
#ifndef NOWORM
  mread(fd, (char *)wsegs, sizeof(wsegs));
  for (tmp = 1; tmp < 32; tmp++)
    if (wsegs[tmp]) {
      wheads[tmp] = wsegs[tmp] = wtmp = newseg();
      while (1) {
        mread(fd, (char *)wtmp, sizeof(struct wseg));
        if (!wtmp->nseg)
          break;
        wheads[tmp]->nseg = wtmp = newseg();
        wheads[tmp] = wtmp;
      }
    }
  mread(fd, (char *)wgrowtime, sizeof(wgrowtime));
#endif /* NOWORM */
}

void mread(int fd, char *buf, unsigned len) {
  int rlen;

  /* Modern: a file being loaded is read from its validated copy */
  ssize_t read_result = rh_mem_read(fd, buf, len);
  if (read_result < 0)
    read_result = read(fd, buf, (size_t)len); /* MODERN: proper POSIX types */
  rlen = (int)read_result; /* MODERN: cast ssize_t to int for compatibility */
  if (rlen !=
      (int)len) { /* MODERN: Cast to int to match rlen type from read() */
    pline("Read %d instead of %u bytes.\n", rlen, len);
    if (restoring) {
      /* Original 1984:
       *   (void) unlink(SAVEF);
       *   error("Error restoring old game.");
       */
      restore_failed("it is truncated"); /* Modern: keep the save */
    }
    panic("Error reading level file.");
  }
}

void mklev(void) {

  if (getbones())
    return;

  in_mklev = TRUE;
  makelevel();
  in_mklev = FALSE;
}
