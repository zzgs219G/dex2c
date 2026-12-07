
/* Lcom/fixture/Base;->label()Ljava/lang/String; */
D2C_METHOD_SECTION JNIEXPORT jstring JNICALL
Java_com_fixture_Base_label__(JNIEnv *env, jobject thiz){
jobject v0 = NULL;
jobject v1 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
L0:
LOGD("0:const-string \x76\x30\x2c\x20\x27\x62\x61\x73\x65\x2d\x6c\x61\x62\x65\x6c\x27");
if (v1) {
LOGD("env->DeleteLocalRef(%p):v1", v1);
env->DeleteLocalRef(v1);
}
v1 = (jstring) env->NewStringUTF(AY_OBFUSCATE("\x62\x61\x73\x65\x2d\x6c\x61\x62\x65\x6c"));
return (jstring) v1;
EX_UnwindBlock: return NULL;
}


/* Lcom/fixture/Base;->twice(I)I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Base_twice__I(JNIEnv *env, jobject thiz, jint p1){
jint v0;
jint v1;
v0 = (jint)p1;
L0:
LOGD("0:mul-int/lit8 \x76\x30\x2c\x20\x76\x31\x2c\x20\x32");
v1 = (v0 * 2);
return (jint) v1;
EX_UnwindBlock: return (jint)0;
}


/* Lcom/fixture/Base;->value()I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Base_value__(JNIEnv *env, jobject thiz){
jobject v0 = NULL;
jint v1;
jclass cls0 = NULL;
jfieldID fld0 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
L0:
LOGD("0:iget \x76\x30\x2c\x20\x76\x31\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x42\x61\x73\x65\x3b\x2d\x3e\x63\x6f\x75\x6e\x74\x65\x72\x20\x49");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v0);
jclass &clz = cls0;
jfieldID &fld = fld0;
D2C_RESOLVE_FIELD(clz, fld, "com/fixture/Base", "counter", "I");
v1 = (jint) env->GetIntField(v0,fld);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
return (jint) v1;
EX_UnwindBlock: return (jint)0;
}


/* Lcom/fixture/Sample;->arith(II)I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Sample_arith__II(JNIEnv *env, jobject thiz, jint p3, jint p4){
jobject v0 = NULL;
jint v1;
jint v2;
jint v3;
jint v4;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jint)p3;
v2 = (jint)p4;
L0:
LOGD("0:if-nez \x76\x34\x2c\x20\x2b\x34");
if(v2 != 0){
goto L3;
}
else {
goto L1;
}
L1:
LOGD("4:neg-int \x76\x30\x2c\x20\x76\x33");
v3 = (- v1);
L2:
return (jint) v3;
L3:
LOGD("8:div-int \x76\x30\x2c\x20\x76\x33\x2c\x20\x76\x34");
{
#define EX_HANDLE EX_UnwindBlock
if (v2 == 0) {
d2c_throw_exception(env, "java/lang/ArithmeticException", "divide by zero");
goto EX_HANDLE;
}
#undef EX_HANDLE
v3 = v1 / v2;
}
LOGD("c:rem-int \x76\x31\x2c\x20\x76\x33\x2c\x20\x76\x34");
{
#define EX_HANDLE EX_UnwindBlock
if (v2 == 0) {
d2c_throw_exception(env, "java/lang/ArithmeticException", "divide by zero");
goto EX_HANDLE;
}
#undef EX_HANDLE
v4 = v1 % v2;
}
LOGD("10:add-int/2addr \x76\x30\x2c\x20\x76\x31");
v3 = (v3 + v4);
LOGD("12:div-int/lit8 \x76\x31\x2c\x20\x76\x33\x2c\x20\x37");
{
#define EX_HANDLE EX_UnwindBlock
if (7 == 0) {
d2c_throw_exception(env, "java/lang/ArithmeticException", "divide by zero");
goto EX_HANDLE;
}
#undef EX_HANDLE
v4 = v1 / 7;
}
LOGD("16:add-int/2addr \x76\x30\x2c\x20\x76\x31");
v3 = (v3 + v4);
goto L2;
EX_UnwindBlock: return (jint)0;
}


/* Lcom/fixture/Sample;->bitops(II)I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Sample_bitops__II(JNIEnv *env, jobject thiz, jint p3, jint p4){
jobject v0 = NULL;
jint v1;
jint v2;
jint v3;
jint v4;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jint)p3;
v2 = (jint)p4;
L0:
LOGD("0:and-int \x76\x30\x2c\x20\x76\x33\x2c\x20\x76\x34");
v3 = (v1 & v2);
LOGD("4:xor-int \x76\x31\x2c\x20\x76\x33\x2c\x20\x76\x34");
v4 = (v1 ^ v2);
LOGD("8:or-int/2addr \x76\x30\x2c\x20\x76\x31");
v3 = (v3 | v4);
LOGD("a:shl-int/lit8 \x76\x30\x2c\x20\x76\x30\x2c\x20\x32");
v3 = (v3) << (2 & 0x1f);
LOGD("e:shr-int/lit8 \x76\x31\x2c\x20\x76\x33\x2c\x20\x31");
v4 = (v1) >> (1 & 0x1f);
LOGD("12:or-int/2addr \x76\x30\x2c\x20\x76\x31");
v3 = (v3 | v4);
LOGD("14:ushr-int/lit8 \x76\x31\x2c\x20\x76\x33\x2c\x20\x33");
v4 = ((uint32_t) v1) >> (3 & 0x1f);
LOGD("18:or-int/2addr \x76\x30\x2c\x20\x76\x31");
v3 = (v3 | v4);
LOGD("1a:and-int/lit16 \x76\x31\x2c\x20\x76\x33\x2c\x20\x32\x35\x35");
v4 = (v1 & 255);
LOGD("1e:or-int/2addr \x76\x30\x2c\x20\x76\x31");
v3 = (v3 | v4);
v4 = 65535;
LOGD("26:or-int/2addr \x76\x31\x2c\x20\x76\x34");
v4 = (v4 | v2);
LOGD("28:or-int/2addr \x76\x30\x2c\x20\x76\x31");
v3 = (v3 | v4);
return (jint) v3;
EX_UnwindBlock: return (jint)0;
}


/* Lcom/fixture/Sample;->branches(II)I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Sample_branches__II(JNIEnv *env, jobject thiz, jint p2, jint p3){
jobject v0 = NULL;
jint v1;
jint v2;
jint v3;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jint)p2;
v2 = (jint)p3;
L0:
LOGD("0:if-ne \x76\x32\x2c\x20\x76\x33\x2c\x20\x2b\x34");
if(v1 != v2) {
goto L3;
}
else {
goto L1;
}
L1:
v3 = 1;
L2:
return (jint) v3;
L3:
LOGD("8:if-lt \x76\x32\x2c\x20\x76\x33\x2c\x20\x2b\x34");
if(v1 < v2) {
goto L5;
}
else {
goto L4;
}
L4:
v3 = 2;
goto L2;
L5:
LOGD("10:if-le \x76\x32\x2c\x20\x76\x33\x2c\x20\x2b\x34");
if(v1 <= v2) {
goto L7;
}
else {
goto L6;
}
L6:
v3 = 3;
goto L2;
L7:
LOGD("18:if-ge \x76\x32\x2c\x20\x76\x33\x2c\x20\x2b\x34");
if(v1 >= v2) {
goto L9;
}
else {
goto L8;
}
L8:
v3 = 4;
goto L2;
L9:
LOGD("20:if-gt \x76\x32\x2c\x20\x76\x33\x2c\x20\x2b\x34");
if(v1 > v2) {
goto L11;
}
else {
goto L10;
}
L10:
v3 = 5;
goto L2;
L11:
LOGD("28:if-eqz \x76\x32\x2c\x20\x2b\x34");
if(v1 == 0){
goto L13;
}
else {
goto L12;
}
L12:
v3 = 6;
goto L2;
L13:
LOGD("30:if-nez \x76\x33\x2c\x20\x2b\x34");
if(v2 != 0){
goto L15;
}
else {
goto L14;
}
L14:
v3 = 7;
goto L2;
L15:
v3 = 0;
goto L2;
EX_UnwindBlock: return (jint)0;
}


/* Lcom/fixture/Sample;->callStatic(I)I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Sample_callStatic__I(JNIEnv *env, jobject thiz, jint p2){
jobject v0 = NULL;
jint v1;
jint v2;
jint v3;
jclass cls0 = NULL;
jmethodID mth0 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jint)p2;
L0:
LOGD("0:invoke-static \x76\x32\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x42\x61\x73\x65\x3b\x2d\x3e\x74\x77\x69\x63\x65\x28\x49\x29\x49");
{
#define EX_HANDLE EX_UnwindBlock
jclass &clz = cls0;
jmethodID &mid = mth0;
D2C_RESOLVE_STATIC_METHOD(clz, mid, "com/fixture/Base", "twice", "(I)I");
jvalue args[] = {{.i = v1}};
v2 = (jint) env->CallStaticIntMethodA(clz, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("6:move-result \x76\x30");
v3 = (jint) v2;
return (jint) v3;
EX_UnwindBlock: return (jint)0;
}


/* Lcom/fixture/Sample;->cmp(JJ)I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Sample_cmp__JJ(JNIEnv *env, jobject thiz, jlong p2, jlong p4){
jobject v0 = NULL;
jlong v1;
jlong v2;
jint v3;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jlong)p2;
v2 = (jlong)p4;
L0:
LOGD("0:cmp-long \x76\x30\x2c\x20\x76\x32\x2c\x20\x76\x34");
v3 = (v1 == v2) ? 0 : (v1 > v2) ? 1 : -1;
LOGD("4:if-lez \x76\x30\x2c\x20\x2b\x34");
if(v3 <= 0){
goto L3;
}
else {
goto L1;
}
L1:
v3 = 1;
L2:
return (jint) v3;
L3:
LOGD("c:cmp-long \x76\x30\x2c\x20\x76\x32\x2c\x20\x76\x34");
v3 = (v1 == v2) ? 0 : (v1 > v2) ? 1 : -1;
LOGD("10:if-nez \x76\x30\x2c\x20\x2b\x34");
if(v3 != 0){
goto L5;
}
else {
goto L4;
}
L4:
v3 = 0;
goto L2;
L5:
v3 = -1;
goto L2;
EX_UnwindBlock: return (jint)0;
}


/* Lcom/fixture/Sample;->dround(D)D */
D2C_METHOD_SECTION JNIEXPORT jdouble JNICALL
Java_com_fixture_Sample_dround__D(JNIEnv *env, jobject thiz, jdouble p4){
jobject v0 = NULL;
jdouble v1;
jlong v2;
jdouble v3;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jdouble)p4;
L0:
v2 = d2c_double_to_long(v1);
v3 = (jdouble)(v2);
LOGD("4:add-double/2addr \x76\x30\x2c\x20\x76\x34");
v3 = (v3 + v1);
return (jdouble) v3;
EX_UnwindBlock: return (jdouble)0;
}


/* Lcom/fixture/Sample;->f2i(F)I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Sample_f2i__F(JNIEnv *env, jobject thiz, jfloat p2){
jobject v0 = NULL;
jfloat v1;
jint v2;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jfloat)p2;
L0:
v2 = d2c_float_to_int(v1);
LOGD("2:add-int/lit8 \x76\x30\x2c\x20\x76\x30\x2c\x20\x33");
v2 = (v2 + 3);
return (jint) v2;
EX_UnwindBlock: return (jint)0;
}


/* Lcom/fixture/Sample;->firstOf([Ljava/lang/Object;)Ljava/lang/Object; */
D2C_METHOD_SECTION JNIEXPORT jobject JNICALL
Java_com_fixture_Sample_firstOf___3Ljava_lang_Object_2(JNIEnv *env, jobject thiz, jarray p2){
jobject v0 = NULL;
jobject v1 = NULL;
jint v2;
jobject v3 = NULL;
jobject v4 = NULL;
jclass cls0 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jobject)env->NewLocalRef(p2);
L0:
LOGD("0:if-eqz \x76\x32\x2c\x20\x2b\x35");
if(v1 == NULL){
goto L2;
}
else {
goto L1;
}
L1:
LOGD("4:array-length \x76\x30\x2c\x20\x76\x32");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v1);
v2 = env->GetArrayLength((jarray) v1);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("6:if-nez \x76\x30\x2c\x20\x2b\x34");
if(v2 != 0){
goto L4;
}
else {
goto L2;
}
L2:
if (v3) {
LOGD("env->DeleteLocalRef(%p):v3", v3);
env->DeleteLocalRef(v3);
}
v3 = 0;
L3:
return (jobject) v3;
L4:
v2 = 0;
LOGD("10:aget-object \x76\x30\x2c\x20\x76\x32\x2c\x20\x76\x30");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v1);
v4 = (jobject) env->GetObjectArrayElement((jobjectArray) v1, (jint) v2);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
if (v3) {
LOGD("env->DeleteLocalRef(%p):v3", v3);
env->DeleteLocalRef(v3);
}
v3 = (jobject) v4;
LOGD("14:check-cast \x76\x30\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x42\x61\x73\x65\x3b");
{
#define EX_HANDLE EX_UnwindBlock
jclass &clz = cls0;
D2C_RESOLVE_CLASS(clz,"com/fixture/Base");
D2C_CHECK_CAST(v3, clz, "com/fixture/Base");
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
goto L3;
EX_UnwindBlock: return NULL;
}


/* Lcom/fixture/Sample;->fops(FF)F */
D2C_METHOD_SECTION JNIEXPORT jfloat JNICALL
Java_com_fixture_Sample_fops__FF(JNIEnv *env, jobject thiz, jfloat p4, jfloat p5){
jobject v0 = NULL;
jfloat v1;
jfloat v2;
jfloat v3;
jfloat v4;
jfloat v5;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jfloat)p4;
v2 = (jfloat)p5;
L0:
LOGD("0:add-float \x76\x30\x2c\x20\x76\x34\x2c\x20\x76\x35");
v3 = (v1 + v2);
LOGD("4:sub-float \x76\x31\x2c\x20\x76\x34\x2c\x20\x76\x35");
v4 = (v1 - v2);
LOGD("8:mul-float/2addr \x76\x30\x2c\x20\x76\x31");
v3 = (v3 * v4);
LOGD("a:mul-float \x76\x31\x2c\x20\x76\x34\x2c\x20\x76\x35");
v4 = (v1 * v2);
v5 = d2c_bitcast_to_float(1065353216);
LOGD("12:add-float/2addr \x76\x31\x2c\x20\x76\x32");
v4 = (v4 + v5);
LOGD("14:div-float/2addr \x76\x30\x2c\x20\x76\x31");
{
v3 = v3 / v4;
}
return (jfloat) v3;
EX_UnwindBlock: return (jfloat)0;
}


/* Lcom/fixture/Sample;->greet(Ljava/lang/String;)Ljava/lang/String; */
D2C_METHOD_SECTION JNIEXPORT jstring JNICALL
Java_com_fixture_Sample_greet__Ljava_lang_String_2(JNIEnv *env, jobject thiz, jstring p3){
jobject v0 = NULL;
jobject v1 = NULL;
jobject v2 = NULL;
jobject v3 = NULL;
jobject v4 = NULL;
jclass cls0 = NULL;
jmethodID mth0 = NULL, mth1 = NULL, mth2 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jobject)env->NewLocalRef(p3);
L0:
LOGD("0:if-nez \x76\x33\x2c\x20\x2b\x35");
if(v1 != NULL){
goto L3;
}
else {
goto L1;
}
L1:
LOGD("4:const-string \x76\x30\x2c\x20\x27\x6e\x75\x6c\x6c\x2d\x77\x68\x6f\x27");
if (v2) {
LOGD("env->DeleteLocalRef(%p):v2", v2);
env->DeleteLocalRef(v2);
}
v2 = (jstring) env->NewStringUTF(AY_OBFUSCATE("\x6e\x75\x6c\x6c\x2d\x77\x68\x6f"));
L2:
return (jstring) v2;
L3:
LOGD("a:new-instance \x76\x30\x2c\x20\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x42\x75\x69\x6c\x64\x65\x72\x3b");
{
#define EX_HANDLE EX_UnwindBlock
if (v2) {
LOGD("env->DeleteLocalRef(%p):v2", v2);
env->DeleteLocalRef(v2);
}
jclass &clz = cls0;
D2C_RESOLVE_CLASS(clz,"java/lang/StringBuilder");
v2 = (jobject) env->AllocObject(clz);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("e:invoke-direct \x76\x30\x2c\x20\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x42\x75\x69\x6c\x64\x65\x72\x3b\x2d\x3e\x3c\x69\x6e\x69\x74\x3e\x28\x29\x56");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v2);
jclass &clz = cls0;
jmethodID &mid = mth0;
D2C_RESOLVE_METHOD(clz, mid, "java/lang/StringBuilder", "<init>", "()V");
jvalue args[] = {};
env->CallVoidMethodA(v2, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("14:const-string \x76\x31\x2c\x20\x27\x68\x65\x6c\x6c\x6f\x2d\x27");
if (v3) {
LOGD("env->DeleteLocalRef(%p):v3", v3);
env->DeleteLocalRef(v3);
}
v3 = (jstring) env->NewStringUTF(AY_OBFUSCATE("\x68\x65\x6c\x6c\x6f\x2d"));
LOGD("18:invoke-virtual \x76\x30\x2c\x20\x76\x31\x2c\x20\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x42\x75\x69\x6c\x64\x65\x72\x3b\x2d\x3e\x61\x70\x70\x65\x6e\x64\x28\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x3b\x29\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x42\x75\x69\x6c\x64\x65\x72\x3b");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v2);
jclass &clz = cls0;
jmethodID &mid = mth1;
D2C_RESOLVE_METHOD(clz, mid, "java/lang/StringBuilder", "append", "(Ljava/lang/String;)Ljava/lang/StringBuilder;");
jvalue args[] = {{.l = v3}};
v4 = (jobject) env->CallObjectMethodA(v2, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("1e:move-result-object \x76\x30");
if (v2) {
LOGD("env->DeleteLocalRef(%p):v2", v2);
env->DeleteLocalRef(v2);
}
v2 = (jobject) v4;
LOGD("20:invoke-virtual \x76\x30\x2c\x20\x76\x33\x2c\x20\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x42\x75\x69\x6c\x64\x65\x72\x3b\x2d\x3e\x61\x70\x70\x65\x6e\x64\x28\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x3b\x29\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x42\x75\x69\x6c\x64\x65\x72\x3b");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v2);
jclass &clz = cls0;
jmethodID &mid = mth1;
D2C_RESOLVE_METHOD(clz, mid, "java/lang/StringBuilder", "append", "(Ljava/lang/String;)Ljava/lang/StringBuilder;");
jvalue args[] = {{.l = v1}};
v4 = (jobject) env->CallObjectMethodA(v2, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("26:move-result-object \x76\x30");
if (v2) {
LOGD("env->DeleteLocalRef(%p):v2", v2);
env->DeleteLocalRef(v2);
}
v2 = (jobject) v4;
LOGD("28:invoke-virtual \x76\x30\x2c\x20\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x42\x75\x69\x6c\x64\x65\x72\x3b\x2d\x3e\x74\x6f\x53\x74\x72\x69\x6e\x67\x28\x29\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x3b");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v2);
jclass &clz = cls0;
jmethodID &mid = mth2;
D2C_RESOLVE_METHOD(clz, mid, "java/lang/StringBuilder", "toString", "()Ljava/lang/String;");
jvalue args[] = {};
v4 = (jstring) env->CallObjectMethodA(v2, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("2e:move-result-object \x76\x30");
if (v2) {
LOGD("env->DeleteLocalRef(%p):v2", v2);
env->DeleteLocalRef(v2);
}
v2 = (jobject) v4;
goto L2;
EX_UnwindBlock: return NULL;
}


/* Lcom/fixture/Sample;->guarded(Ljava/lang/String;)I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Sample_guarded__Ljava_lang_String_2(JNIEnv *env, jobject thiz, jstring p2){
jobject v0 = NULL;
jobject v1 = NULL;
jint v2;
jint v3;
jobject v4 = NULL;
jthrowable exception;
jclass cls0 = NULL;
jmethodID mth0 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jobject)env->NewLocalRef(p2);
L0:
LOGD("0:invoke-static \x76\x32\x2c\x20\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x49\x6e\x74\x65\x67\x65\x72\x3b\x2d\x3e\x70\x61\x72\x73\x65\x49\x6e\x74\x28\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x3b\x29\x49");
{
#define EX_HANDLE EX_LandingPad_0
jclass &clz = cls0;
jmethodID &mid = mth0;
D2C_RESOLVE_STATIC_METHOD(clz, mid, "java/lang/Integer", "parseInt", "(Ljava/lang/String;)I");
jvalue args[] = {{.l = v1}};
v2 = (jint) env->CallStaticIntMethodA(clz, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
L1:
LOGD("6:move-result \x76\x30");
v3 = (jint) v2;
L2:
return (jint) v3;
L3:
LOGD("a:move-exception \x76\x30");
if (v4) {
LOGD("env->DeleteLocalRef(%p):v4", v4);
env->DeleteLocalRef(v4);
}
v4 = exception;
v3 = -1;
goto L2;
L4:
LOGD("10:move-exception \x76\x30");
if (v4) {
LOGD("env->DeleteLocalRef(%p):v4", v4);
env->DeleteLocalRef(v4);
}
v4 = exception;
v3 = -2;
goto L2;

EX_LandingPad_0:
D2C_GET_PENDING_EX
if(d2c_is_instance_of(env, exception, "java/lang/NumberFormatException")) {
goto L3;
}
if(d2c_is_instance_of(env, exception, "java/lang/Throwable")) {
goto L4;
}
D2C_GOTO_UNWINDBLOCK
EX_UnwindBlock: return (jint)0;
}


/* Lcom/fixture/Sample;->isBase(Ljava/lang/Object;)Z */
D2C_METHOD_SECTION JNIEXPORT jboolean JNICALL
Java_com_fixture_Sample_isBase__Ljava_lang_Object_2(JNIEnv *env, jobject thiz, jobject p2){
jobject v0 = NULL;
jobject v1 = NULL;
jint v2;
jclass cls0 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jobject)env->NewLocalRef(p2);
L0:
LOGD("0:instance-of \x76\x30\x2c\x20\x76\x32\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x42\x61\x73\x65\x3b");
{
#define EX_HANDLE EX_UnwindBlock
jclass &clz = cls0;
D2C_RESOLVE_CLASS(clz,"com/fixture/Base");
v2 = d2c_is_instance_of(env, v1, clz);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
return (jboolean) v2;
EX_UnwindBlock: return (jboolean)0;
}


/* Lcom/fixture/Sample;->longMath(IJ)I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Sample_longMath__IJ(JNIEnv *env, jobject thiz, jint p5, jlong p6){
jobject v0 = NULL;
jint v1;
jlong v2;
jlong v3;
jlong v4;
jint v5;
jclass cls0 = NULL;
jfieldID fld0 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jint)p5;
v2 = (jlong)p6;
L0:
LOGD("0:iget-wide \x76\x30\x2c\x20\x76\x34\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x53\x61\x6d\x70\x6c\x65\x3b\x2d\x3e\x74\x6f\x74\x61\x6c\x20\x4a");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v0);
jclass &clz = cls0;
jfieldID &fld = fld0;
D2C_RESOLVE_FIELD(clz, fld, "com/fixture/Sample", "total", "J");
v3 = (jlong) env->GetLongField(v0,fld);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
v4 = (jlong)(v1);
LOGD("6:add-long/2addr \x76\x30\x2c\x20\x76\x32");
v3 = (v3 + v4);
LOGD("8:iput-wide \x76\x30\x2c\x20\x76\x34\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x53\x61\x6d\x70\x6c\x65\x3b\x2d\x3e\x74\x6f\x74\x61\x6c\x20\x4a");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v0);
jclass &clz = cls0;
jfieldID &fld = fld0;
D2C_RESOLVE_FIELD(clz, fld, "com/fixture/Sample", "total", "J");
env->SetLongField(v0,fld,(jlong) v3);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("c:iget-wide \x76\x30\x2c\x20\x76\x34\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x53\x61\x6d\x70\x6c\x65\x3b\x2d\x3e\x74\x6f\x74\x61\x6c\x20\x4a");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v0);
jclass &clz = cls0;
jfieldID &fld = fld0;
D2C_RESOLVE_FIELD(clz, fld, "com/fixture/Sample", "total", "J");
v3 = (jlong) env->GetLongField(v0,fld);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("10:add-long/2addr \x76\x30\x2c\x20\x76\x36");
v3 = (v3 + v2);
v5 = (jint)(v3);
return (jint) v5;
EX_UnwindBlock: return (jint)0;
}


/* Lcom/fixture/Sample;->makeLabel(Ljava/lang/String;)Ljava/lang/String; */
D2C_METHOD_SECTION JNIEXPORT jstring JNICALL
Java_com_fixture_Sample_makeLabel__Ljava_lang_String_2(JNIEnv *env, jobject thiz, jstring p3){
jobject v0 = NULL;
jobject v1 = NULL;
jobject v2 = NULL;
jobject v3 = NULL;
jobject v4 = NULL;
jclass cls0 = NULL,cls1 = NULL;
jmethodID mth0 = NULL, mth1 = NULL, mth2 = NULL, mth3 = NULL, mth4 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jobject)env->NewLocalRef(p3);
L0:
LOGD("0:new-instance \x76\x30\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x42\x61\x73\x65\x3b");
{
#define EX_HANDLE EX_UnwindBlock
if (v2) {
LOGD("env->DeleteLocalRef(%p):v2", v2);
env->DeleteLocalRef(v2);
}
jclass &clz = cls0;
D2C_RESOLVE_CLASS(clz,"com/fixture/Base");
v2 = (jobject) env->AllocObject(clz);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("4:invoke-direct \x76\x30\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x42\x61\x73\x65\x3b\x2d\x3e\x3c\x69\x6e\x69\x74\x3e\x28\x29\x56");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v2);
jclass &clz = cls0;
jmethodID &mid = mth0;
D2C_RESOLVE_METHOD(clz, mid, "com/fixture/Base", "<init>", "()V");
jvalue args[] = {};
env->CallVoidMethodA(v2, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("a:new-instance \x76\x31\x2c\x20\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x42\x75\x69\x6c\x64\x65\x72\x3b");
{
#define EX_HANDLE EX_UnwindBlock
if (v3) {
LOGD("env->DeleteLocalRef(%p):v3", v3);
env->DeleteLocalRef(v3);
}
jclass &clz = cls1;
D2C_RESOLVE_CLASS(clz,"java/lang/StringBuilder");
v3 = (jobject) env->AllocObject(clz);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("e:invoke-direct \x76\x31\x2c\x20\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x42\x75\x69\x6c\x64\x65\x72\x3b\x2d\x3e\x3c\x69\x6e\x69\x74\x3e\x28\x29\x56");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v3);
jclass &clz = cls1;
jmethodID &mid = mth1;
D2C_RESOLVE_METHOD(clz, mid, "java/lang/StringBuilder", "<init>", "()V");
jvalue args[] = {};
env->CallVoidMethodA(v3, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("14:invoke-virtual \x76\x30\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x42\x61\x73\x65\x3b\x2d\x3e\x6c\x61\x62\x65\x6c\x28\x29\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x3b");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v2);
jclass &clz = cls0;
jmethodID &mid = mth2;
D2C_RESOLVE_METHOD(clz, mid, "com/fixture/Base", "label", "()Ljava/lang/String;");
jvalue args[] = {};
v4 = (jstring) env->CallObjectMethodA(v2, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("1a:move-result-object \x76\x30");
if (v2) {
LOGD("env->DeleteLocalRef(%p):v2", v2);
env->DeleteLocalRef(v2);
}
v2 = (jobject) v4;
LOGD("1c:invoke-virtual \x76\x31\x2c\x20\x76\x30\x2c\x20\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x42\x75\x69\x6c\x64\x65\x72\x3b\x2d\x3e\x61\x70\x70\x65\x6e\x64\x28\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x3b\x29\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x42\x75\x69\x6c\x64\x65\x72\x3b");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v3);
jclass &clz = cls1;
jmethodID &mid = mth3;
D2C_RESOLVE_METHOD(clz, mid, "java/lang/StringBuilder", "append", "(Ljava/lang/String;)Ljava/lang/StringBuilder;");
jvalue args[] = {{.l = v2}};
v4 = (jobject) env->CallObjectMethodA(v3, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("22:move-result-object \x76\x30");
if (v2) {
LOGD("env->DeleteLocalRef(%p):v2", v2);
env->DeleteLocalRef(v2);
}
v2 = (jobject) v4;
LOGD("24:invoke-virtual \x76\x30\x2c\x20\x76\x33\x2c\x20\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x42\x75\x69\x6c\x64\x65\x72\x3b\x2d\x3e\x61\x70\x70\x65\x6e\x64\x28\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x3b\x29\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x42\x75\x69\x6c\x64\x65\x72\x3b");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v2);
jclass &clz = cls1;
jmethodID &mid = mth3;
D2C_RESOLVE_METHOD(clz, mid, "java/lang/StringBuilder", "append", "(Ljava/lang/String;)Ljava/lang/StringBuilder;");
jvalue args[] = {{.l = v1}};
v4 = (jobject) env->CallObjectMethodA(v2, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("2a:move-result-object \x76\x30");
if (v2) {
LOGD("env->DeleteLocalRef(%p):v2", v2);
env->DeleteLocalRef(v2);
}
v2 = (jobject) v4;
LOGD("2c:invoke-virtual \x76\x30\x2c\x20\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x42\x75\x69\x6c\x64\x65\x72\x3b\x2d\x3e\x74\x6f\x53\x74\x72\x69\x6e\x67\x28\x29\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x3b");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v2);
jclass &clz = cls1;
jmethodID &mid = mth4;
D2C_RESOLVE_METHOD(clz, mid, "java/lang/StringBuilder", "toString", "()Ljava/lang/String;");
jvalue args[] = {};
v4 = (jstring) env->CallObjectMethodA(v2, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("32:move-result-object \x76\x30");
if (v2) {
LOGD("env->DeleteLocalRef(%p):v2", v2);
env->DeleteLocalRef(v2);
}
v2 = (jobject) v4;
return (jstring) v2;
EX_UnwindBlock: return NULL;
}


/* Lcom/fixture/Sample;->pick(I)I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Sample_pick__I(JNIEnv *env, jobject thiz, jint p2){
jobject v0 = NULL;
jint v1;
jint v2;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jint)p2;
L0:
switch (v1) {
case 0: goto L3;
case 1: goto L4;
case 2: goto L5;
}
L1:
v2 = -1;
L2:
return (jint) v2;
L3:
v2 = 10;
goto L2;
L4:
v2 = 11;
goto L2;
L5:
v2 = 12;
goto L2;
EX_UnwindBlock: return (jint)0;
}


/* Lcom/fixture/Sample;->ratio2()D */
D2C_METHOD_SECTION JNIEXPORT jdouble JNICALL
Java_com_fixture_Sample_ratio2__(JNIEnv *env, jobject thiz){
jobject v0 = NULL;
jdouble v1;
jdouble v2;
jclass cls0 = NULL;
jfieldID fld0 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
L0:
LOGD("0:iget-wide \x76\x30\x2c\x20\x76\x34\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x53\x61\x6d\x70\x6c\x65\x3b\x2d\x3e\x72\x61\x74\x69\x6f\x20\x44");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v0);
jclass &clz = cls0;
jfieldID &fld = fld0;
D2C_RESOLVE_FIELD(clz, fld, "com/fixture/Sample", "ratio", "D");
v1 = (jdouble) env->GetDoubleField(v0,fld);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
v2 = d2c_bitcast_to_double(4611686018427387904);
LOGD("8:mul-double/2addr \x76\x30\x2c\x20\x76\x32");
v1 = (v1 * v2);
return (jdouble) v1;
EX_UnwindBlock: return (jdouble)0;
}


/* Lcom/fixture/Sample;->ratiof()F */
D2C_METHOD_SECTION JNIEXPORT jfloat JNICALL
Java_com_fixture_Sample_ratiof__(JNIEnv *env, jobject thiz){
jobject v0 = NULL;
jdouble v1;
jfloat v2;
jclass cls0 = NULL;
jfieldID fld0 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
L0:
LOGD("0:iget-wide \x76\x30\x2c\x20\x76\x32\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x53\x61\x6d\x70\x6c\x65\x3b\x2d\x3e\x72\x61\x74\x69\x6f\x20\x44");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v0);
jclass &clz = cls0;
jfieldID &fld = fld0;
D2C_RESOLVE_FIELD(clz, fld, "com/fixture/Sample", "ratio", "D");
v1 = (jdouble) env->GetDoubleField(v0,fld);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
v2 = (jfloat)(v1);
return (jfloat) v2;
EX_UnwindBlock: return (jfloat)0;
}


/* Lcom/fixture/Sample;->shift(JI)J */
D2C_METHOD_SECTION JNIEXPORT jlong JNICALL
Java_com_fixture_Sample_shift__JI(JNIEnv *env, jobject thiz, jlong p6, jint p8){
jobject v0 = NULL;
jlong v1;
jint v2;
jlong v3;
jlong v4;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jlong)p6;
v2 = (jint)p8;
L0:
LOGD("0:shl-long \x76\x30\x2c\x20\x76\x36\x2c\x20\x76\x38");
v3 = (v1) << (v2 & 0x3f);
v4 = 3;
LOGD("6:ushr-long \x76\x32\x2c\x20\x76\x36\x2c\x20\x76\x32");
v4 = ((uint64_t) v1) >> (v4 & 0x3f);
LOGD("a:or-long/2addr \x76\x30\x2c\x20\x76\x32");
v3 = (v3 | v4);
v4 = 1;
LOGD("e:shr-long \x76\x32\x2c\x20\x76\x36\x2c\x20\x76\x32");
v4 = (v1) >> (v4 & 0x3f);
LOGD("12:and-long/2addr \x76\x30\x2c\x20\x76\x32");
v3 = (v3 & v4);
return (jlong) v3;
EX_UnwindBlock: return (jlong)0;
}


/* Lcom/fixture/Sample;->sizeOf(Ljava/util/List;)I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Sample_sizeOf__Ljava_util_List_2(JNIEnv *env, jobject thiz, jobject p2){
jobject v0 = NULL;
jobject v1 = NULL;
jint v2;
jint v3;
jclass cls0 = NULL;
jmethodID mth0 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jobject)env->NewLocalRef(p2);
L0:
LOGD("0:if-nez \x76\x32\x2c\x20\x2b\x34");
if(v1 != NULL){
goto L3;
}
else {
goto L1;
}
L1:
v2 = -1;
L2:
return (jint) v2;
L3:
LOGD("8:invoke-interface \x76\x32\x2c\x20\x4c\x6a\x61\x76\x61\x2f\x75\x74\x69\x6c\x2f\x4c\x69\x73\x74\x3b\x2d\x3e\x73\x69\x7a\x65\x28\x29\x49");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v1);
jclass &clz = cls0;
jmethodID &mid = mth0;
D2C_RESOLVE_METHOD(clz, mid, "java/util/List", "size", "()I");
jvalue args[] = {};
v3 = (jint) env->CallIntMethodA(v1, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("e:move-result \x76\x30");
v2 = (jint) v3;
goto L2;
EX_UnwindBlock: return (jint)0;
}


/* Lcom/fixture/Sample;->sparse(I)I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Sample_sparse__I(JNIEnv *env, jobject thiz, jint p2){
jobject v0 = NULL;
jint v1;
jint v2;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jint)p2;
L0:
switch (v1) {
case 1: goto L3;
case 1000: goto L4;
case 100000: goto L5;
}
L1:
v2 = 0;
L2:
return (jint) v2;
L3:
v2 = 1;
goto L2;
L4:
v2 = 2;
goto L2;
L5:
v2 = 3;
goto L2;
EX_UnwindBlock: return (jint)0;
}


/* Lcom/fixture/Sample;->sum([I)I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Sample_sum___3I(JNIEnv *env, jobject thiz, jarray p5){
jobject v0 = NULL;
jobject v1 = NULL;
jint v2;
jint v3;
jint v4;
jint v5;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jobject)env->NewLocalRef(p5);
L0:
v2 = 0;
v2 = 0;
v2 = 0;
v2 = 0;
LOGD("2:if-eqz \x76\x35\x2c\x20\x2b\x35");
if(v1 == NULL){
goto L2;
}
else {
goto L1;
}
L1:
LOGD("6:array-length \x76\x30\x2c\x20\x76\x35");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v1);
v3 = env->GetArrayLength((jarray) v1);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("8:if-nez \x76\x30\x2c\x20\x2b\x34");
if(v3 != 0){
goto L4;
}
else {
goto L2;
}
L2:
v4 = v2;
L3:
return (jint) v4;
L4:
v3 = v2;
v4 = v2;
L5:
LOGD("14:array-length \x76\x33\x2c\x20\x76\x35");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v1);
v5 = env->GetArrayLength((jarray) v1);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("16:if-ge \x76\x30\x2c\x20\x76\x33\x2c\x20\x2b\x38");
if(v3 >= v5) {
goto L7;
}
else {
goto L6;
}
L6:
LOGD("1a:aget \x76\x33\x2c\x20\x76\x35\x2c\x20\x76\x30");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v1);
{jint val;env->GetIntArrayRegion((jintArray) v1, (jint) v3, 1, &val);v5 = val;}
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("1e:add-int/2addr \x76\x32\x2c\x20\x76\x33");
v4 = (v4 + v5);
LOGD("20:add-int/lit8 \x76\x30\x2c\x20\x76\x30\x2c\x20\x31");
v3 = (v3 + 1);
goto L5;
L7:
LOGD("26:aput \x76\x32\x2c\x20\x76\x35\x2c\x20\x76\x31");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v1);
{jint val = v4;env->SetIntArrayRegion((jintArray) v1, (jint) v2, 1, &val);}
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
goto L3;
EX_UnwindBlock: return (jint)0;
}


/* Lcom/fixture/Sample;->swap(Ljava/lang/Object;)Ljava/lang/Object; */
D2C_METHOD_SECTION JNIEXPORT jobject JNICALL
Java_com_fixture_Sample_swap__Ljava_lang_Object_2(JNIEnv *env, jobject thiz, jobject p2){
jobject v0 = NULL;
jobject v1 = NULL;
jobject v2 = NULL;
jobject v3 = NULL;
jclass cls0 = NULL;
jfieldID fld0 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
v1 = (jobject)env->NewLocalRef(p2);
L0:
LOGD("0:iget-object \x76\x30\x2c\x20\x76\x31\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x53\x61\x6d\x70\x6c\x65\x3b\x2d\x3e\x73\x6c\x6f\x74\x20\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x4f\x62\x6a\x65\x63\x74\x3b");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v0);
jclass &clz = cls0;
jfieldID &fld = fld0;
D2C_RESOLVE_FIELD(clz, fld, "com/fixture/Sample", "slot", "Ljava/lang/Object;");
v2 = (jobject) env->GetObjectField(v0,fld);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
if (v3) {
LOGD("env->DeleteLocalRef(%p):v3", v3);
env->DeleteLocalRef(v3);
}
v3 = (jobject) v2;
LOGD("4:iput-object \x76\x32\x2c\x20\x76\x31\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x53\x61\x6d\x70\x6c\x65\x3b\x2d\x3e\x73\x6c\x6f\x74\x20\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x4f\x62\x6a\x65\x63\x74\x3b");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v0);
jclass &clz = cls0;
jfieldID &fld = fld0;
D2C_RESOLVE_FIELD(clz, fld, "com/fixture/Sample", "slot", "Ljava/lang/Object;");
env->SetObjectField(v0,fld,(jobject) v1);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
return (jobject) v3;
EX_UnwindBlock: return NULL;
}


/* Lcom/fixture/Sample;->table()[I */
D2C_METHOD_SECTION JNIEXPORT jarray JNICALL
Java_com_fixture_Sample_table__(JNIEnv *env, jobject thiz){
jobject v0 = NULL;
jint v1;
jobject v2 = NULL;
jclass cls0 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
L0:
v1 = 8;
LOGD("4:new-array \x76\x30\x2c\x20\x76\x30\x2c\x20\x5b\x49");
{
#define EX_HANDLE EX_UnwindBlock
if (v1 < 0) {
d2c_throw_exception(env, "java/lang/NegativeArraySizeException", "negative array size");
goto EX_HANDLE;
}
if (v2) {
LOGD("env->DeleteLocalRef(%p):v2", v2);
env->DeleteLocalRef(v2);
}
v2 = (jarray) env->NewIntArray((jint) v1);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("8:fill-array-data \x76\x30\x2c\x20\x2b\x34\x20\x28\x30\x78\x37\x29");
{
static const unsigned char data[] = {3, 0, 0, 0, 1, 0, 0, 0, 4, 0, 0, 0, 1, 0, 0, 0, 5, 0, 0, 0, 9, 0, 0, 0, 2, 0, 0, 0, 6, 0, 0, 0};
env->SetIntArrayRegion((jintArray) v2, 0, 8, (const jint *) data);
}
return (jarray) v2;
EX_UnwindBlock: return (jarray)0;
}


/* Lcom/fixture/Sample;->tag()Ljava/lang/String; */
D2C_METHOD_SECTION JNIEXPORT jstring JNICALL
Java_com_fixture_Sample_tag__(JNIEnv *env, jobject thiz){
jobject v0 = NULL;
jclass cls0 = NULL;
jfieldID fld0 = NULL;
L0:
LOGD("0:sget-object \x76\x30\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x53\x61\x6d\x70\x6c\x65\x3b\x2d\x3e\x54\x41\x47\x20\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x3b");
{
#define EX_HANDLE EX_UnwindBlock
if (v0) {
LOGD("env->DeleteLocalRef(%p):v0", v0);
env->DeleteLocalRef(v0);
}
jclass &clz = cls0;
jfieldID &fld = fld0;
D2C_RESOLVE_STATIC_FIELD(clz, fld, "com/fixture/Sample", "TAG", "Ljava/lang/String;");
v0 = (jstring) env->GetStaticObjectField(clz,fld);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
return (jstring) v0;
EX_UnwindBlock: return NULL;
}


/* Lcom/fixture/Sample;->upLabel()Ljava/lang/String; */
D2C_METHOD_SECTION JNIEXPORT jstring JNICALL
Java_com_fixture_Sample_upLabel__(JNIEnv *env, jobject thiz){
jobject v0 = NULL;
jobject v1 = NULL;
jobject v2 = NULL;
jclass cls0 = NULL;
jmethodID mth0 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
L0:
LOGD("0:invoke-super \x76\x31\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x42\x61\x73\x65\x3b\x2d\x3e\x6c\x61\x62\x65\x6c\x28\x29\x4c\x6a\x61\x76\x61\x2f\x6c\x61\x6e\x67\x2f\x53\x74\x72\x69\x6e\x67\x3b");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v0);
jclass &clz = cls0;
jmethodID &mid = mth0;
D2C_RESOLVE_METHOD(clz, mid, "com/fixture/Base", "label", "()Ljava/lang/String;");
jvalue args[] = {};
v1 = (jstring) env->CallNonvirtualObjectMethodA(v0, clz, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("6:move-result-object \x76\x30");
if (v2) {
LOGD("env->DeleteLocalRef(%p):v2", v2);
env->DeleteLocalRef(v2);
}
v2 = (jobject) v1;
return (jstring) v2;
EX_UnwindBlock: return NULL;
}


/* Lcom/fixture/Sample;->value()I */
D2C_METHOD_SECTION JNIEXPORT jint JNICALL
Java_com_fixture_Sample_value__(JNIEnv *env, jobject thiz){
jobject v0 = NULL;
jint v1;
jint v2;
jclass cls0 = NULL;
jmethodID mth0 = NULL;
v0 = (jobject)env->NewLocalRef(thiz);
L0:
LOGD("0:invoke-super \x76\x31\x2c\x20\x4c\x63\x6f\x6d\x2f\x66\x69\x78\x74\x75\x72\x65\x2f\x42\x61\x73\x65\x3b\x2d\x3e\x76\x61\x6c\x75\x65\x28\x29\x49");
{
#define EX_HANDLE EX_UnwindBlock
D2C_NOT_NULL(v0);
jclass &clz = cls0;
jmethodID &mid = mth0;
D2C_RESOLVE_METHOD(clz, mid, "com/fixture/Base", "value", "()I");
jvalue args[] = {};
v1 = (jint) env->CallNonvirtualIntMethodA(v0, clz, mid, args);
D2C_CHECK_PENDING_EX;
#undef EX_HANDLE
}
LOGD("6:move-result \x76\x30");
v2 = (jint) v1;
LOGD("8:add-int/lit8 \x76\x30\x2c\x20\x76\x30\x2c\x20\x31\x30");
v2 = (v2 + 10);
return (jint) v2;
EX_UnwindBlock: return (jint)0;
}

