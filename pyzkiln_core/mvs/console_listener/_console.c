// Copyright IBM Corp. 2026.
/*
 * _console.c — Python C extension
 *
 * Wraps z/OS __console2() so Python code can block-wait for operator
 * MODIFY and STOP commands, and send WTO replies back to the console.
 *
 * Exposed Python API (only built on z/OS):
 *
 *   from console_listener._console import wait_for_command, wto_reply
 *   from console_listener._console import CC_MODIFY, CC_STOP
 *
 *   cmd_type, text = wait_for_command()
 *       Blocks until the operator issues F jobname,APPL=<text> or
 *       P jobname.  Returns (CC_MODIFY, str) or (CC_STOP, "").
 *       Returns (0, "") on error.
 *
 *   wto_reply(text: str)
 *       Sends a WTO message back to the operator console.
 */

#define _OPEN_SYS
#define _XOPEN_SOURCE 600

#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <string.h>
#include <sys/__messag.h>

#define MAX_CMD_LEN 128

/* ------------------------------------------------------------------ */
/* wait_for_command()                                                   */
/* ------------------------------------------------------------------ */
static PyObject *
py_wait_for_command(PyObject *self, PyObject *args)
{
    (void)self;
    (void)args;

    struct __cons_msg2 cons;
    char               cmd_buf[MAX_CMD_LEN];
    int                cmd_type = 0;
    int                rc;

    memset(&cons,    0, sizeof(cons));
    memset(cmd_buf,  0, sizeof(cmd_buf));
    cons.__cm2_format = __CONSOLE_FORMAT_2;

    /*
     * Passing cmd_buf as the second argument puts the task into a
     * genuine MVS wait state, which is required for MODIFY routing.
     * Passing NULL returns immediately and causes IEE342I TASK BUSY.
     */
    Py_BEGIN_ALLOW_THREADS
    rc = __console2(&cons, cmd_buf, &cmd_type);
    Py_END_ALLOW_THREADS

    /*
     * __console2() returns the length of text received (>= 0) on
     * success, or -1 on error.  The previous check (rc != 0) was
     * treating every successful receive as an error.
     */
    if (rc < 0) {
        /* Error — return (0, "") to caller */
        return Py_BuildValue("(iO)", 0, PyUnicode_FromString(""));
    }

    /* Strip trailing blanks from MODIFY text */
    if (cmd_type == _CC_modify) {
        int i;
        for (i = (int)strlen(cmd_buf) - 1; i >= 0 && cmd_buf[i] == ' '; i--)
            cmd_buf[i] = '\0';
    }

    /*
     * cmd_buf is EBCDIC (IBM-1047).  Decode it explicitly rather than
     * letting Py_BuildValue("s") assume UTF-8, which raises
     * UnicodeDecodeError on z/OS.
     */
    PyObject *text = PyUnicode_Decode(cmd_buf, strlen(cmd_buf), "cp1047", "replace");
    if (text == NULL)
        return NULL;

    PyObject *result = Py_BuildValue("(iO)", cmd_type, text);
    Py_DECREF(text);
    return result;
}

/* ------------------------------------------------------------------ */
/* wto_reply(text)                                                      */
/* ------------------------------------------------------------------ */
static PyObject *
py_wto_reply(PyObject *self, PyObject *args)
{
    (void)self;

    PyObject *unicode_text;
    if (!PyArg_ParseTuple(args, "U", &unicode_text))
        return NULL;

    /*
     * The console expects EBCDIC (IBM-1047).  Encode the Python
     * unicode string to cp1047 bytes before passing to __console2().
     */
    PyObject *encoded = PyUnicode_AsEncodedString(unicode_text, "cp1047", "replace");
    if (encoded == NULL)
        return NULL;

    char      *buf = PyBytes_AS_STRING(encoded);
    Py_ssize_t len = PyBytes_GET_SIZE(encoded);

    struct __cons_msg2 reply;
    int                cmd_type;

    memset(&reply, 0, sizeof(reply));
    reply.__cm2_format    = __CONSOLE_FORMAT_2;
    reply.__cm2_msglength = (unsigned int)len;
    reply.__cm2_msg       = buf;

    __console2(&reply, NULL, &cmd_type);

    Py_DECREF(encoded);
    Py_RETURN_NONE;
}

/* ------------------------------------------------------------------ */
/* Module definition                                                    */
/* ------------------------------------------------------------------ */
static PyMethodDef ConsoleMethods[] = {
    {"wait_for_command", py_wait_for_command, METH_NOARGS,
     "Block until an operator MODIFY or STOP command arrives.\n"
     "Returns (cmd_type: int, text: str)."},
    {"wto_reply", py_wto_reply, METH_VARARGS,
     "Send a WTO reply message to the operator console."},
    {NULL, NULL, 0, NULL}
};

static struct PyModuleDef ConsoleModule = {
    PyModuleDef_HEAD_INIT,
    "_console",
    "z/OS operator console interface",
    -1,
    ConsoleMethods
};

PyMODINIT_FUNC
PyInit__console(void)
{
    PyObject *m = PyModule_Create(&ConsoleModule);
    if (m == NULL)
        return NULL;

    /* Export the command-type constants */
    PyModule_AddIntConstant(m, "CC_MODIFY", _CC_modify);
    PyModule_AddIntConstant(m, "CC_STOP",   _CC_stop);

    return m;
}

