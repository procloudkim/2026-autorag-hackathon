import {randomUUID} from 'node:crypto';
import * as mailbox from '../../lib/mailbox.mjs';
import {createHandlers} from '../../lib/v1.mjs';

export default createHandlers({mailbox, now: Date.now, uuid: randomUUID}).companies;
