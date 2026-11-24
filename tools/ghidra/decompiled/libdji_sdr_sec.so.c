// ==== __cxa_finalize @ 0001081c (size~12) ====

void __cxa_finalize(void)

{
  (*(code *)PTR___cxa_finalize_00012f98)();
  return;
}


// ==== __cxa_atexit @ 00010828 (size~12) ====

void __cxa_atexit(void)

{
  (*(code *)PTR___cxa_atexit_00012f9c)();
  return;
}


// ==== AES_set_encrypt_key @ 00010834 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int AES_set_encrypt_key(uchar *userKey,int bits,AES_KEY *key)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_AES_set_encrypt_key_00012fa0)(userKey);
  return iVar1;
}


// ==== AES_encrypt @ 00010840 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void AES_encrypt(uchar *in,uchar *out,AES_KEY *key)

{
  (*(code *)PTR_AES_encrypt_00012fa4)(in);
  return;
}


// ==== __stack_chk_fail @ 0001084c (size~12) ====

void __stack_chk_fail(void)

{
  (*(code *)PTR___stack_chk_fail_00012fa8)();
  return;
}


// ==== param_import_user @ 00010858 (size~12) ====

void param_import_user(void)

{
  (*(code *)PTR_param_import_user_00012fac)();
  return;
}


// ==== duss_log_gen_head @ 00010864 (size~12) ====

void duss_log_gen_head(void)

{
  (*(code *)PTR_duss_log_gen_head_00012fb0)();
  return;
}


// ==== duss_log_print @ 00010870 (size~12) ====

void duss_log_print(void)

{
  (*(code *)PTR_duss_log_print_00012fb4)();
  return;
}


// ==== derive_upek @ 0001087c (size~12) ====

void derive_upek(void)

{
  (*(code *)PTR_derive_upek_00012fb8)();
  return;
}


// ==== param_set_key @ 00010888 (size~12) ====

void param_set_key(void)

{
  (*(code *)PTR_param_set_key_00012fbc)();
  return;
}


// ==== param_str2tag @ 00010894 (size~12) ====

void param_str2tag(void)

{
  (*(code *)PTR_param_str2tag_00012fc0)();
  return;
}


// ==== param_get @ 000108a0 (size~12) ====

void param_get(void)

{
  (*(code *)PTR_param_get_00012fc4)();
  return;
}


// ==== derive_sym_key @ 000108ac (size~12) ====

void derive_sym_key(void)

{
  (*(code *)PTR_derive_sym_key_00012fc8)();
  return;
}


// ==== memset @ 000108b8 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void * memset(void *__s,int __c,size_t __n)

{
  void *pvVar1;
  
  pvVar1 = (void *)(*(code *)PTR_memset_00012fcc)(__s);
  return pvVar1;
}


// ==== crc32 @ 000108c4 (size~12) ====

void crc32(void)

{
  (*(code *)PTR_crc32_00012fd0)();
  return;
}


// ==== bin2hex @ 000108d0 (size~12) ====

void bin2hex(void)

{
  (*(code *)PTR_bin2hex_00012fd4)();
  return;
}


// ==== fopen @ 000108dc (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

FILE * fopen(char *__filename,char *__modes)

{
  FILE *pFVar1;
  
  pFVar1 = (FILE *)(*(code *)PTR_fopen_00012fd8)(__filename);
  return pFVar1;
}


// ==== fread @ 000108e8 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

size_t fread(void *__ptr,size_t __size,size_t __n,FILE *__stream)

{
  size_t sVar1;
  
  sVar1 = (*(code *)PTR_fread_00012fdc)(__ptr);
  return sVar1;
}


// ==== fclose @ 000108f4 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fclose(FILE *__stream)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_fclose_00012fe0)(__stream);
  return iVar1;
}


// ==== fwrite @ 00010900 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

size_t fwrite(void *__ptr,size_t __size,size_t __n,FILE *__s)

{
  size_t sVar1;
  
  sVar1 = (*(code *)PTR_fwrite_00012fe4)(__ptr);
  return sVar1;
}


// ==== fflush @ 0001090c (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fflush(FILE *__stream)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_fflush_00012fe8)(__stream);
  return iVar1;
}


// ==== fileno @ 00010918 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fileno(FILE *__stream)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_fileno_00012fec)(__stream);
  return iVar1;
}


// ==== fsync @ 00010924 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fsync(int __fd)

{
  int iVar1;
  
  iVar1 = (*(code *)PTR_fsync_00012ff0)(__fd);
  return iVar1;
}


// ==== time @ 00010930 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

time_t time(time_t *__timer)

{
  time_t tVar1;
  
  tVar1 = (*(code *)PTR_time_00012ff4)(__timer);
  return tVar1;
}


// ==== srand48 @ 0001093c (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void srand48(long __seedval)

{
  (*(code *)PTR_srand48_00012ff8)(__seedval);
  return;
}


// ==== lrand48 @ 00010948 (size~12) ====

/* WARNING: Unknown calling convention -- yet parameter storage is locked */

long lrand48(void)

{
  long lVar1;
  
  lVar1 = (*(code *)PTR_lrand48_00012ffc)();
  return lVar1;
}


// ==== _FINI_0 @ 00010954 (size~28) ====

void _FINI_0(void)

{
  __cxa_finalize(DAT_00010970 + 0x10968);
  return;
}


// ==== FUN_00010974 @ 00010974 (size~56) ====

undefined4 FUN_00010974(undefined4 param_1)

{
  undefined4 uVar1;
  
  uVar1 = __cxa_atexit(param_1,0,DAT_000109ac + 0x10998);
  return uVar1;
}


// ==== FUN_000109b0 @ 000109b0 (size~32) ====

void FUN_000109b0(uchar *param_1,uchar *param_2,uchar *param_3)

{
  AES_KEY AStack_104;
  
  AES_set_encrypt_key(param_3,0x80,&AStack_104);
  AES_encrypt(param_2,param_1,&AStack_104);
  return;
}


// ==== FUN_000109d0 @ 000109d0 (size~128) ====

void FUN_000109d0(int param_1,int param_2,undefined4 param_3,char *param_4)

{
  byte *pbVar1;
  int iVar2;
  int iVar3;
  int iVar4;
  int *piVar5;
  byte local_34 [16];
  int local_24;
  
  piVar5 = *(int **)(DAT_00010a50 + 0x109e0 + DAT_00010a54);
  local_24 = *piVar5;
  *param_4 = *param_4 + '\x01';
  FUN_000109b0(local_34,param_4);
  iVar4 = 0;
  do {
    *(byte *)(param_1 + iVar4) = local_34[iVar4] ^ *(byte *)(param_2 + iVar4);
    iVar4 = iVar4 + 1;
  } while (iVar4 != 0x10);
  *param_4 = *param_4 + '\x01';
  FUN_000109b0(local_34,param_4,param_3);
  iVar4 = 0;
  do {
    iVar2 = param_2 + iVar4;
    pbVar1 = local_34 + iVar4;
    iVar3 = param_1 + iVar4;
    iVar4 = iVar4 + 1;
    *(byte *)(iVar3 + 0x10) = *(byte *)(iVar2 + 0x10) ^ *pbVar1;
  } while (iVar4 != 4);
  if (local_24 != *piVar5) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(0x14);
  }
  return;
}


// ==== FUN_00010a58 @ 00010a58 (size~134) ====

void FUN_00010a58(undefined4 param_1)

{
  int iVar1;
  int iVar2;
  undefined4 uVar3;
  int *piVar4;
  undefined1 auStack_94 [128];
  int local_14;
  
  piVar4 = *(int **)(DAT_00010ae4 + 0x10a62 + DAT_00010ae8);
  local_14 = *piVar4;
  iVar1 = param_import_user(DAT_00010ae0,0x1000,1);
  if (iVar1 == 0) {
    derive_upek(auStack_94);
    param_set_key(auStack_94,0x80);
    uVar3 = param_str2tag(DAT_00010af8 + 0x10abe);
    param_get(uVar3,param_1,0x10,0,0);
  }
  else {
    iVar2 = duss_log_gen_head(0x53,0,auStack_94,0x80,DAT_00010aec + 0x10a82,DAT_00010af0 + 0x10a84,
                              0x38);
    if (iVar2 != 0) {
      duss_log_print(0x53,0,auStack_94,DAT_00010af4 + 0x10aa6,iVar1);
    }
  }
  if (local_14 != *piVar4) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(iVar1);
  }
  return;
}


// ==== FUN_00010afc @ 00010afc (size~74) ====

void FUN_00010afc(undefined4 param_1)

{
  int iVar1;
  undefined4 uVar2;
  int *piVar3;
  undefined1 auStack_24 [16];
  int local_14;
  
  piVar3 = *(int **)(DAT_00010b48 + 0x10b06 + DAT_00010b4c);
  local_14 = *piVar3;
  iVar1 = FUN_00010a58(auStack_24);
  if (iVar1 < 0) {
    uVar2 = 0xffffffff;
  }
  else {
    derive_sym_key(param_1,0x80,auStack_24,0x80,DAT_00010b50 + 0x10b20,0xb);
    uVar2 = 0;
  }
  if (local_14 != *piVar3) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(uVar2);
  }
  return;
}


// ==== FUN_00010b54 @ 00010b54 (size~288) ====

void FUN_00010b54(undefined4 *param_1)

{
  int iVar1;
  undefined4 uVar2;
  undefined4 *puVar3;
  undefined4 uVar4;
  undefined4 *puVar5;
  int *piVar6;
  undefined1 auStack_11c [12];
  undefined4 local_110;
  undefined1 auStack_10c [16];
  undefined4 local_fc [6];
  int local_e4;
  undefined1 auStack_e0 [68];
  undefined1 auStack_9c [128];
  int local_1c;
  
  piVar6 = *(int **)(DAT_00010c74 + 0x10b5e + DAT_00010c78);
  local_1c = *piVar6;
  iVar1 = FUN_00010afc(auStack_10c);
  if (iVar1 < 0) {
    iVar1 = duss_log_gen_head(0x53,0,auStack_9c,0x80,DAT_00010c7c + 0x10b7a,DAT_00010c80 + 0x10b7c,
                              0x93);
    if (iVar1 != 0) {
      duss_log_print(0x53,0,auStack_9c,DAT_00010c84 + 0x10b9e);
    }
  }
  else {
    puVar3 = local_fc;
    puVar5 = param_1;
    do {
      uVar2 = *puVar5;
      uVar4 = puVar5[1];
      puVar5 = puVar5 + 2;
      *puVar3 = uVar2;
      puVar3[1] = uVar4;
      puVar3 = puVar3 + 2;
    } while (puVar5 != param_1 + 6);
    *puVar3 = *puVar5;
    memset(auStack_11c,0,0x10);
    local_110 = param_1[1];
    FUN_000109d0(local_fc + 2,param_1 + 2,auStack_10c,auStack_11c);
    iVar1 = crc32(0,local_fc,0x18);
    if (iVar1 == local_e4) {
      uVar2 = 0;
      goto LAB_00010c64;
    }
    iVar1 = duss_log_gen_head(0x53,0,auStack_9c,0x80,DAT_00010c88 + 0x10bf6,DAT_00010c8c + 0x10bf4,
                              0xa0);
    if (iVar1 != 0) {
      duss_log_print(0x53,0,auStack_9c,DAT_00010c90 + 0x10c14);
    }
    memset(auStack_e0,0,0x41);
    bin2hex(auStack_e0,0x41,param_1,0x1c);
    iVar1 = duss_log_gen_head(0x53,0,auStack_9c,0x80,DAT_00010c94 + 0x10c36,DAT_00010c98 + 0x10c38,
                              0xa3);
    if (iVar1 != 0) {
      duss_log_print(0x53,0,auStack_9c,DAT_00010c9c + 0x10c5a,auStack_e0);
    }
  }
  uVar2 = 0xffffffff;
LAB_00010c64:
  if (local_1c != *piVar6) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(uVar2);
  }
  return;
}


// ==== FUN_00010ca0 @ 00010ca0 (size~146) ====

void FUN_00010ca0(void *param_1)

{
  FILE *__stream;
  size_t sVar1;
  int iVar2;
  int *piVar3;
  undefined1 auStack_9c [128];
  int local_1c;
  
  piVar3 = *(int **)(DAT_00010d34 + 0x10caa + DAT_00010d38);
  local_1c = *piVar3;
  __stream = fopen((char *)(DAT_00010d40 + 0x10cb8),(char *)(DAT_00010d3c + 0x10cba));
  if (__stream != (FILE *)0x0) {
    sVar1 = fread(param_1,1,0x3c,__stream);
    iVar2 = fclose(__stream);
    if ((-1 < iVar2) && (0x3b < (int)sVar1)) {
      iVar2 = FUN_00010b54(param_1);
      if (iVar2 < 0) {
        iVar2 = duss_log_gen_head(0x53,0,auStack_9c,0x80,DAT_00010d44 + 0x10cf2,
                                  DAT_00010d48 + 0x10cf4,0xb4);
        if (iVar2 != 0) {
          duss_log_print(0x53,0,auStack_9c,DAT_00010d4c + 0x10d14);
        }
        sVar1 = 0xffffffff;
      }
      goto LAB_00010d20;
    }
  }
  sVar1 = 0xfffffffe;
LAB_00010d20:
  if (local_1c != *piVar3) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(sVar1);
  }
  return;
}


// ==== FUN_00010d50 @ 00010d50 (size~172) ====

void FUN_00010d50(void *param_1)

{
  int iVar1;
  FILE *__s;
  int *piVar2;
  size_t sVar3;
  int iVar4;
  undefined1 auStack_9c [128];
  int local_1c;
  
  iVar4 = DAT_00010dfc + 0x10d5a;
  piVar2 = *(int **)(iVar4 + DAT_00010e00);
  local_1c = *piVar2;
  iVar1 = FUN_00010b54();
  if (iVar1 < 0) {
    iVar1 = duss_log_gen_head(0x53,0,auStack_9c,0x80,DAT_00010e04 + 0x10d78,DAT_00010e08 + 0x10d76,
                              0xbe);
    if (iVar1 != 0) {
      duss_log_print(0x53,0,auStack_9c,DAT_00010e0c + 0x10d96);
    }
  }
  else {
    __s = fopen((char *)(DAT_00010e10 + 0x10da2),(char *)(DAT_00010e14 + 0x10da4));
    if (__s != (FILE *)0x0) {
      sVar3 = fwrite(param_1,1,0x3c,__s);
      fflush(__s);
      if (**(int **)(iVar4 + DAT_00010e18) == 0) {
        iVar1 = (int)*(short *)((int)&__s->_IO_read_base + 2);
      }
      else {
        iVar1 = fileno(__s);
      }
      if (-1 < iVar1) {
        fsync(iVar1);
      }
      iVar1 = fclose(__s);
      if (-1 < iVar1) goto LAB_00010dea;
    }
  }
  sVar3 = 0xffffffff;
LAB_00010dea:
  if (local_1c != *piVar2) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(sVar3);
  }
  return;
}


// ==== dji_sdr_secret_code_read @ 00010e1c (size~204) ====

void dji_sdr_secret_code_read(undefined4 *param_1,int param_2)

{
  int iVar1;
  undefined4 uVar2;
  undefined4 uVar3;
  int *piVar4;
  undefined4 *puVar5;
  undefined4 *puVar6;
  undefined4 local_11c [15];
  undefined1 auStack_e0 [68];
  undefined1 auStack_9c [128];
  int local_1c;
  
  piVar4 = *(int **)(DAT_00010ee8 + 0x10e26 + DAT_00010eec);
  local_1c = *piVar4;
  if (0x1b < param_2) {
    iVar1 = FUN_00010ca0(local_11c);
    if (-1 < iVar1) {
      puVar6 = local_11c;
      puVar5 = param_1;
      do {
        uVar2 = *puVar6;
        uVar3 = puVar6[1];
        puVar6 = puVar6 + 2;
        *puVar5 = uVar2;
        puVar5[1] = uVar3;
        puVar5 = puVar5 + 2;
      } while (puVar6 != local_11c + 6);
      *puVar5 = *puVar6;
      memset(auStack_e0,0,0x41);
      bin2hex(auStack_e0,0x41,param_1,0x1c);
      iVar1 = duss_log_gen_head(0x53,3,auStack_9c,0x80,DAT_00010efc + 0x10eaa,DAT_00010f00 + 0x10eac
                                ,0xd4);
      if (iVar1 != 0) {
        duss_log_print(0x53,3,auStack_9c,DAT_00010f04 + 0x10ece,auStack_e0);
      }
      uVar2 = 0x1c;
      goto LAB_00010ed8;
    }
    iVar1 = duss_log_gen_head(0x53,0,auStack_9c,0x80,DAT_00010ef0 + 0x10e46,DAT_00010ef4 + 0x10e48,
                              0xcd);
    if (iVar1 != 0) {
      duss_log_print(0x53,0,auStack_9c,DAT_00010ef8 + 0x10e6a);
    }
  }
  uVar2 = 0xffffffff;
LAB_00010ed8:
  if (local_1c != *piVar4) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(uVar2);
  }
  return;
}


// ==== FUN_00010f08 @ 00010f08 (size~252) ====

void FUN_00010f08(undefined4 param_1)

{
  int iVar1;
  undefined4 uVar2;
  int *piVar3;
  undefined1 auStack_140 [12];
  undefined4 local_134;
  undefined1 auStack_130 [16];
  undefined1 auStack_120 [16];
  undefined1 auStack_110 [20];
  undefined1 auStack_fc [4];
  undefined4 local_f8;
  undefined1 auStack_f4 [20];
  undefined1 auStack_e0 [68];
  undefined1 auStack_9c [128];
  int local_1c;
  
  piVar3 = *(int **)(DAT_00011004 + 0x10f14 + DAT_00011008);
  local_1c = *piVar3;
  iVar1 = FUN_00010afc(auStack_130);
  if (-1 < iVar1) {
    iVar1 = dji_sdr_secret_code_read(auStack_fc,0x1c);
    if (iVar1 < 0) {
      iVar1 = duss_log_gen_head(0x53,0,auStack_9c,0x80,DAT_0001100c + 0x10f3e,DAT_00011010 + 0x10f40
                                ,0x137);
      if (iVar1 != 0) {
        duss_log_print(0x53,0,auStack_9c,DAT_00011014 + 0x10f62);
      }
    }
    else {
      memset(auStack_140,0,0x10);
      local_134 = local_f8;
      FUN_000109d0(auStack_110,auStack_f4,auStack_130,auStack_140);
      iVar1 = FUN_00010a58(auStack_120);
      if (-1 < iVar1) {
        derive_sym_key(param_1,0x80,auStack_120,0x80,auStack_110,0x10);
        memset(auStack_e0,0,0x41);
        bin2hex(auStack_e0,0x41,param_1,0x10);
        iVar1 = duss_log_gen_head(0x53,3,auStack_9c,0x80,DAT_00011018 + 0x10fc6,
                                  DAT_0001101c + 0x10fc8,0x14a);
        if (iVar1 != 0) {
          duss_log_print(0x53,3,auStack_9c,DAT_00011020 + 0x10fec,auStack_e0);
        }
        uVar2 = 0;
        goto LAB_00010ff0;
      }
    }
  }
  uVar2 = 0xffffffff;
LAB_00010ff0:
  if (local_1c != *piVar3) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(uVar2);
  }
  return;
}


// ==== dji_sdr_secret_code_generate @ 00011024 (size~296) ====

void dji_sdr_secret_code_generate(int *param_1,int param_2)

{
  undefined4 uVar1;
  int iVar2;
  time_t __seedval;
  long lVar3;
  int iVar4;
  int *piVar5;
  int *piVar6;
  int *piVar7;
  undefined1 auStack_15c [12];
  int local_150;
  undefined4 local_14c;
  undefined4 uStack_148;
  undefined4 uStack_144;
  undefined4 uStack_140;
  undefined1 auStack_13c [16];
  undefined4 local_12c;
  undefined4 uStack_128;
  undefined4 uStack_124;
  undefined4 uStack_120;
  undefined4 local_11c;
  int local_118 [7];
  undefined1 auStack_fc [4];
  int local_f8;
  undefined1 auStack_e0 [68];
  undefined1 auStack_9c [128];
  int local_1c;
  
  piVar7 = *(int **)(DAT_0001114c + 0x11030 + DAT_00011150);
  local_1c = *piVar7;
  if (0x1b < param_2) {
    local_118[1] = 1;
    local_118[0] = 0;
    iVar2 = dji_sdr_secret_code_read(auStack_fc,0x1c);
    if (iVar2 < 0) {
      memset(auStack_fc,0,0x1c);
    }
    else {
      local_118[1] = local_f8 + 1;
    }
    __seedval = time((time_t *)0x0);
    srand48(__seedval);
    iVar2 = 0;
    do {
      lVar3 = lrand48();
      auStack_15c[iVar2 + 0x10] = (char)lVar3 + (char)(lVar3 / 0xff);
      iVar2 = iVar2 + 1;
    } while (iVar2 != 0x10);
    local_118[2] = local_14c;
    local_118[3] = uStack_148;
    local_118[4] = uStack_144;
    local_118[5] = uStack_140;
    local_118[6] = crc32(0,local_118,0x18);
    iVar2 = FUN_00010afc(auStack_13c);
    if (-1 < iVar2) {
      memset(auStack_15c,0,0x10);
      local_150 = local_118[1];
      FUN_000109d0(&local_12c,local_118 + 2,auStack_13c,auStack_15c);
      local_118[2] = local_12c;
      local_118[3] = uStack_128;
      local_118[4] = uStack_124;
      local_118[5] = uStack_120;
      local_118[6] = local_11c;
      piVar6 = local_118;
      piVar5 = param_1;
      do {
        iVar2 = *piVar6;
        iVar4 = piVar6[1];
        piVar6 = piVar6 + 2;
        *piVar5 = iVar2;
        piVar5[1] = iVar4;
        piVar5 = piVar5 + 2;
      } while (piVar6 != local_118 + 6);
      *piVar5 = *piVar6;
      memset(auStack_e0,0,0x41);
      bin2hex(auStack_e0,0x41,param_1,0x1c);
      iVar2 = duss_log_gen_head(0x53,3,auStack_9c,0x80,DAT_00011154 + 0x11110,DAT_00011158 + 0x11112
                                ,0x105);
      if (iVar2 != 0) {
        duss_log_print(0x53,3,auStack_9c,DAT_0001115c + 0x11136,auStack_e0);
      }
      uVar1 = 0x1c;
      goto LAB_0001113a;
    }
  }
  uVar1 = 0xffffffff;
LAB_0001113a:
  if (local_1c != *piVar7) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(uVar1);
  }
  return;
}


// ==== dji_sdr_secret_code_save @ 00011160 (size~232) ====

void dji_sdr_secret_code_save(undefined4 *param_1,int param_2)

{
  int iVar1;
  undefined4 uVar2;
  int iVar3;
  int *piVar4;
  undefined4 *puVar5;
  undefined4 *puVar6;
  undefined4 local_11c [9];
  undefined4 local_f8;
  undefined1 auStack_e0 [68];
  undefined1 auStack_9c [128];
  int local_1c;
  
  piVar4 = *(int **)(DAT_00011248 + 0x1116c + DAT_0001124c);
  local_1c = *piVar4;
  if (0x1b < param_2) {
    iVar1 = FUN_00010b54();
    if (iVar1 < 0) {
      iVar1 = duss_log_gen_head(0x53,0,auStack_9c,0x80,DAT_00011250 + 0x1118c,DAT_00011254 + 0x1118e
                                ,0x10f);
      if (iVar1 != 0) {
        duss_log_print(0x53,0,auStack_9c,DAT_00011258 + 0x111b0);
      }
    }
    else {
      FUN_00010ca0(local_11c);
      puVar6 = local_11c;
      puVar5 = param_1;
      do {
        uVar2 = puVar5[1];
        *puVar6 = *puVar5;
        puVar6[1] = uVar2;
        puVar6 = puVar6 + 2;
        puVar5 = puVar5 + 2;
      } while (puVar5 != param_1 + 6);
      *puVar6 = *puVar5;
      local_f8 = 0;
      iVar1 = FUN_00010d50(local_11c);
      memset(auStack_e0,0,0x41);
      bin2hex(auStack_e0,0x41,param_1,0x1c);
      iVar3 = duss_log_gen_head(0x53,3,auStack_9c,0x80,DAT_0001125c + 0x11206,DAT_00011260 + 0x11208
                                ,0x123);
      if (iVar3 != 0) {
        duss_log_print(0x53,3,auStack_9c,DAT_00011264 + 0x1122c,auStack_e0);
      }
      if (iVar1 == 0x3c) {
        uVar2 = 0;
        goto LAB_00011236;
      }
    }
  }
  uVar2 = 0xffffffff;
LAB_00011236:
  if (local_1c != *piVar4) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(uVar2);
  }
  return;
}


// ==== dji_sdr_session_key_create @ 00011268 (size~486) ====

void dji_sdr_session_key_create(uint *param_1,int *param_2,undefined4 *param_3,int *param_4)

{
  int iVar1;
  undefined4 uVar2;
  time_t __seedval;
  long lVar3;
  uint uVar4;
  uint uVar5;
  uint *puVar6;
  int *piVar7;
  undefined4 *puVar8;
  uint *puVar9;
  undefined4 *puVar10;
  undefined1 auStack_160 [12];
  int local_154;
  undefined1 auStack_150 [16];
  undefined4 local_140;
  undefined4 uStack_13c;
  undefined4 uStack_138;
  undefined4 uStack_134;
  undefined4 local_130;
  undefined1 auStack_12c [4];
  uint local_128;
  uint local_110 [3];
  undefined4 local_104 [5];
  uint auStack_f0 [17];
  undefined1 auStack_ac [128];
  int local_2c;
  
  piVar7 = *(int **)(DAT_00011450 + 0x11278 + DAT_00011454);
  local_2c = *piVar7;
  if ((((param_1 != (uint *)0x0) && (param_2 != (int *)0x0)) && (0x1f < *param_2)) &&
     (((param_3 != (undefined4 *)0x0 && (param_4 != (int *)0x0)) &&
      ((0xf < *param_4 && (iVar1 = FUN_00010f08(auStack_150), -1 < iVar1)))))) {
    iVar1 = FUN_00010ca0(auStack_12c);
    if (iVar1 < 0) {
      iVar1 = duss_log_gen_head(0x53,0,auStack_ac,0x80,DAT_00011458 + 0x112c4,DAT_0001145c + 0x112c6
                                ,0x15b);
      if (iVar1 != 0) {
        duss_log_print(0x53,0,auStack_ac,DAT_00011460 + 0x112e8);
      }
    }
    else {
      __seedval = time((time_t *)0x0);
      srand48(__seedval);
      iVar1 = 0;
      do {
        lVar3 = lrand48();
        *(byte *)((int)param_3 + iVar1) =
             *(byte *)((int)local_104 + iVar1) ^ (char)lVar3 + (char)(lVar3 / 0xff);
        iVar1 = iVar1 + 1;
      } while (iVar1 != 0x10);
      local_110[0] = 1;
      if (local_110[1] < local_128) {
        local_110[2] = 0;
      }
      local_110[1] = local_128;
      local_110[2] = local_110[2] + 1;
      puVar10 = local_104;
      puVar8 = param_3;
      do {
        uVar2 = puVar8[1];
        *puVar10 = *puVar8;
        puVar10[1] = uVar2;
        puVar10 = puVar10 + 2;
        puVar8 = puVar8 + 2;
      } while (puVar8 != param_3 + 4);
      puVar6 = local_110;
      local_104[4] = crc32(0,puVar6,0x1c);
      memset(auStack_160,0,0x10);
      local_154 = local_110[2];
      FUN_000109d0(&local_140,local_104,auStack_150,auStack_160);
      local_104[0] = local_140;
      local_104[1] = uStack_13c;
      local_104[2] = uStack_138;
      local_104[3] = uStack_134;
      local_104[4] = local_130;
      iVar1 = FUN_00010d50(auStack_12c);
      if (-1 < iVar1) {
        puVar9 = param_1;
        do {
          uVar4 = *puVar6;
          uVar5 = puVar6[1];
          puVar6 = puVar6 + 2;
          *puVar9 = uVar4;
          puVar9[1] = uVar5;
          puVar9 = puVar9 + 2;
        } while (puVar6 != auStack_f0);
        *param_4 = 0x10;
        *param_2 = 0x20;
        memset(auStack_f0,0,0x41);
        bin2hex(auStack_f0,0x41,param_1,0x20);
        iVar1 = duss_log_gen_head(0x53,3,auStack_ac,0x80,DAT_00011464 + 0x113d4,
                                  DAT_00011468 + 0x113d6,0x183);
        if (iVar1 != 0) {
          duss_log_print(0x53,3,auStack_ac,DAT_0001146c + 0x113fa,auStack_f0);
        }
        bin2hex(auStack_f0,0x41,param_3,0x10);
        iVar1 = duss_log_gen_head(0x53,3,auStack_ac,0x80,DAT_00011470 + 0x11410,
                                  DAT_00011474 + 0x11412,0x185);
        if (iVar1 != 0) {
          duss_log_print(0x53,3,auStack_ac,DAT_00011478 + 0x11436,auStack_f0);
        }
        uVar2 = 0;
        goto LAB_0001143a;
      }
    }
  }
  uVar2 = 0xffffffff;
LAB_0001143a:
  if (local_2c != *piVar7) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(uVar2);
  }
  return;
}


// ==== dji_sdr_session_key_decrypt @ 0001147c (size~594) ====

void dji_sdr_session_key_decrypt(uint *param_1,int param_2,uint *param_3,int param_4)

{
  int iVar1;
  uint *puVar2;
  uint uVar3;
  undefined4 uVar4;
  uint uVar5;
  uint *puVar6;
  int *piVar7;
  undefined1 auStack_150 [12];
  uint local_144;
  undefined1 auStack_140 [16];
  uint local_130 [4];
  uint uStack_120;
  undefined1 auStack_11c [28];
  uint local_100 [8];
  undefined1 auStack_e0 [68];
  undefined1 auStack_9c [128];
  int local_1c;
  
  piVar7 = *(int **)(DAT_000116d0 + 0x1148a + DAT_000116d4);
  local_1c = *piVar7;
  if (((param_1 != (uint *)0x0) && (0x1f < param_2)) && (0xf < param_4)) {
    memset(auStack_e0,0,0x41);
    bin2hex(auStack_e0,0x41,param_1,0x20);
    iVar1 = duss_log_gen_head(0x53,3,auStack_9c,0x80,DAT_000116d8 + 0x114c4,DAT_000116dc + 0x114c6,
                              0x192);
    if (iVar1 != 0) {
      duss_log_print(0x53,3,auStack_9c,DAT_000116e0 + 0x114ea,auStack_e0);
    }
    iVar1 = FUN_00010ca0(auStack_11c);
    if (iVar1 < 0) {
      iVar1 = duss_log_gen_head(0x53,0,auStack_9c,0x80,DAT_000116e4 + 0x114fe,DAT_000116e8 + 0x11500
                                ,0x196);
      if (iVar1 != 0) {
        uVar4 = 0;
        iVar1 = DAT_000116ec + 0x11526;
LAB_0001165a:
        duss_log_print(0x53,uVar4,auStack_9c,iVar1);
      }
    }
    else {
      if (param_1[2] < local_100[2]) {
        iVar1 = duss_log_gen_head(0x53,3,auStack_9c,0x80,DAT_000116f0 + 0x11536,
                                  DAT_000116f4 + 0x11538,0x19c);
        if (iVar1 != 0) {
          duss_log_print(0x53,3,auStack_9c,DAT_000116f8 + 0x1155a);
        }
      }
      iVar1 = FUN_00010f08(auStack_140);
      if (iVar1 == 0) {
        memset(auStack_150,0,0x10);
        local_144 = param_1[2];
        puVar6 = param_1 + 3;
        FUN_000109d0(local_130,puVar6,auStack_140,auStack_150);
        puVar2 = local_130;
        do {
          uVar3 = *puVar2;
          uVar5 = puVar2[1];
          puVar2 = puVar2 + 2;
          *puVar6 = uVar3;
          puVar6[1] = uVar5;
          puVar6 = puVar6 + 2;
        } while (puVar2 != &uStack_120);
        *puVar6 = *puVar2;
        uVar3 = crc32(0,param_1,0x1c);
        if (uVar3 == param_1[7]) {
          puVar2 = local_100;
          puVar6 = param_1 + 8;
          do {
            uVar3 = param_1[1];
            *puVar2 = *param_1;
            puVar2[1] = uVar3;
            puVar2 = puVar2 + 2;
            param_1 = param_1 + 2;
          } while (param_1 != puVar6);
          iVar1 = FUN_00010d50(auStack_11c);
          if (-1 < iVar1) {
            puVar2 = local_130;
            puVar6 = param_3;
            do {
              uVar3 = *puVar2;
              uVar5 = puVar2[1];
              puVar2 = puVar2 + 2;
              *puVar6 = uVar3;
              puVar6[1] = uVar5;
              puVar6 = puVar6 + 2;
            } while (puVar2 != &uStack_120);
            bin2hex(auStack_e0,0x41,param_3,0x10);
            iVar1 = duss_log_gen_head(0x53,3,auStack_9c,0x80,DAT_00011720 + 0x1168c,
                                      DAT_00011724 + 0x1168e,0x1bd);
            if (iVar1 != 0) {
              duss_log_print(0x53,3,auStack_9c,DAT_00011728 + 0x116b2,auStack_e0);
            }
            uVar4 = 0x10;
            goto LAB_000116bc;
          }
          iVar1 = duss_log_gen_head(0x53,3,auStack_9c,0x80,DAT_00011714 + 0x11636,
                                    DAT_00011718 + 0x11638,0x1b6);
          if (iVar1 != 0) {
            uVar4 = 3;
            iVar1 = DAT_0001171c + 0x1165c;
            goto LAB_0001165a;
          }
        }
        else {
          iVar1 = duss_log_gen_head(0x53,3,auStack_9c,0x80,DAT_00011708 + 0x115e6,
                                    DAT_0001170c + 0x115e8,0x1b0);
          if (iVar1 != 0) {
            uVar4 = 3;
            iVar1 = DAT_00011710 + 0x1160c;
            goto LAB_0001165a;
          }
        }
      }
      else {
        iVar1 = duss_log_gen_head(0x53,3,auStack_9c,0x80,DAT_000116fc + 0x1156e,
                                  DAT_00011700 + 0x11570,0x1a3);
        if (iVar1 != 0) {
          uVar4 = 3;
          iVar1 = DAT_00011704 + 0x11596;
          goto LAB_0001165a;
        }
      }
    }
  }
  uVar4 = 0xffffffff;
LAB_000116bc:
  if (local_1c != *piVar7) {
                    /* WARNING: Subroutine does not return */
    __stack_chk_fail(uVar4);
  }
  return;
}


// ==== __cxa_finalize @ 00014000 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __cxa_finalize(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __cxa_atexit @ 00014004 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __cxa_atexit(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== AES_set_encrypt_key @ 00014008 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int AES_set_encrypt_key(uchar *userKey,int bits,AES_KEY *key)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== AES_encrypt @ 0001400c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void AES_encrypt(uchar *in,uchar *out,AES_KEY *key)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __aeabi_unwind_cpp_pr0 @ 00014010 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __aeabi_unwind_cpp_pr0(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== __stack_chk_fail @ 00014014 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void __stack_chk_fail(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== param_import_user @ 0001401c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void param_import_user(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== duss_log_gen_head @ 00014020 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void duss_log_gen_head(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== duss_log_print @ 00014024 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void duss_log_print(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== derive_upek @ 00014028 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void derive_upek(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== param_set_key @ 0001402c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void param_set_key(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== param_str2tag @ 00014030 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void param_str2tag(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== param_get @ 00014034 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void param_get(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== derive_sym_key @ 00014038 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void derive_sym_key(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== memset @ 0001403c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void * memset(void *__s,int __c,size_t __n)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== crc32 @ 00014040 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void crc32(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== bin2hex @ 00014044 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */

void bin2hex(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fopen @ 00014048 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

FILE * fopen(char *__filename,char *__modes)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fread @ 0001404c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

size_t fread(void *__ptr,size_t __size,size_t __n,FILE *__stream)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fclose @ 00014050 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fclose(FILE *__stream)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fwrite @ 00014054 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

size_t fwrite(void *__ptr,size_t __size,size_t __n,FILE *__s)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fflush @ 00014058 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fflush(FILE *__stream)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fileno @ 0001405c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fileno(FILE *__stream)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== fsync @ 00014060 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

int fsync(int __fd)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== time @ 00014068 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

time_t time(time_t *__timer)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== srand48 @ 0001406c (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

void srand48(long __seedval)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


// ==== lrand48 @ 00014070 (size~1) ====

/* WARNING: Control flow encountered bad instruction data */
/* WARNING: Unknown calling convention -- yet parameter storage is locked */

long lrand48(void)

{
                    /* WARNING: Bad instruction - Truncating control flow here */
  halt_baddata();
}


