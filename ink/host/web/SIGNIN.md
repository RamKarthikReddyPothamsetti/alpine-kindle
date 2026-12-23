# Signing in to websites

He signs in once, in a normal Chrome window on the computer. Web uses the same profile afterwards, without a window. Nothing here reads, prints or copies a password: Chrome keeps them, locked with his keychain.

**The first time, or for a new website:** `web signin https://the.website` (without an address: an empty window). The Kindle says "You are signing in on your computer", for only one Chrome can use a profile at a time. He signs in, then quits that Chrome (Cmd+Q; closing only the window is not enough). Web goes on by itself where he was, after about 2 seconds.
**On the Kindle itself** he can sign in, too: the keyboard opens in name and password fields, and a window for signing in that a website opens after his tap works. Websites that refuse a Chrome without a window (a few big ones do) need the way above.

## Taking over the profile that he has now (once, together with him)
The two halves have the same Chrome and the same user of the Mac, so the profile goes along as it is, sign-ins included. All steps are his or done while he watches:
1. Stop the old half (`alpine off`) and see that no Chrome of it is left. **Web is away from here until step 4.**
2. If the new half has run already: stop `web serve`, and put its own empty profile aside: rename `profile` in `~/Library/Application Support/Chalk/web`.
3. Copy the folder of the old profile, whole, to that place as `profile`: `cp -cRp "<old profile>" "$HOME/Library/Application Support/Chalk/web/profile"`, then `chmod 700` on it. (`-c`: a copy that needs no space. The old one stays as it is, so the old half still works if this one is not good enough.)
4. Start `web serve`, open a website on the Kindle where he is signed in, and look whether he still is. The first start may ask on the Mac whether Chrome may use its keychain entry: he answers that himself.
5. Only after some days, when he says so: the old profile to the trash.

What can go wrong: **both halves must not run on copies of one profile for long.** Some websites give a new cookie at each visit and take back the old one; then the older copy is signed out there. So after step 4 only one of the two is used.
**On another computer** (the Linux machine of row 167) the cookies cannot be read, for they are locked with the keychain of this Mac. There he signs in once more with `web signin`.
