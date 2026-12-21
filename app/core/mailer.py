"""Optional legacy plan email. Composing and delivering are separate operations."""
from datetime import datetime
from email.message import EmailMessage
from html import escape
import os
import smtplib
import ssl

from app.core.plan_records import entries_for_day


def _lines(values):
    if isinstance(values,str):
        values=values.splitlines()
    return [str(v).strip() for v in (values or []) if str(v).strip()]


def _list(values, ordered=False):
    tag = 'ol' if ordered else 'ul'
    return '<'+tag+' style="margin:5px 0 14px;padding-left:22px">'+''.join(
        '<li>'+escape(line)+'</li>' for line in values)+'</'+tag+'>'


def render_plan(plan):
    """Render only food names, timings, portions, directions and shopping items."""
    title='Your kitchen plan'
    plain=[title]
    body=['<h1 style="font:600 30px Georgia,serif;margin:12px 0 20px">'+title+'</h1>']
    summary=str(plan.get('summary_message') or '').strip()
    if summary:
        plain.extend(['',summary])
        body.append('<p>'+escape(summary).replace('\n','<br>')+'</p>')
    for day in plan.get('days',[]):
        dishes=list(entries_for_day(day))
        if not dishes:
            continue
        label=str(day.get('date') or 'Plan')
        try:
            label=datetime.fromisoformat(label).strftime('%A, %B %d, %Y').replace(' 0',' ')
        except ValueError:
            pass
        plain.extend(['',label])
        body.append('<h2 style="font:600 22px Georgia,serif;border-top:1px solid #dee1d9;padding-top:20px">'+escape(label)+'</h2>')
        for _,meal in dishes:
            name=str(meal.get('name') or '')
            serves='Serves '+str(meal['servings']) if meal.get('servings') else ''
            meta=' · '.join(str(part) for part in [meal.get('time'),meal.get('label'),serves] if part)
            plain.extend(['',*([meta] if meta else []),name])
            body.append('<section style="margin:16px 0 24px"><div style="font-size:14px;color:#526254">'+
                        escape(meta)+'</div><h3 style="font-size:18px;margin:4px 0 10px">'+escape(name)+'</h3>')
            for field,heading,ordered in [('ingredients','Ingredients',False),('instructions','Steps',True)]:
                values=_lines(meal.get(field))
                if values:
                    plain.extend([heading,*[(str(index)+'. ' if ordered else '• ')+line for index,line in enumerate(values,1)]])
                    body.append('<strong>'+heading+'</strong>'+_list(values,ordered))
            body.append('</section>')
    groceries=_lines(plan.get('shopping_list'))
    if groceries:
        plain.extend(['','Shopping list',*['• '+item for item in groceries]])
        body.append('<div style="background:#edf2e8;border-radius:16px;padding:18px"><h2 style="margin-top:0;font:600 22px Georgia,serif">Shopping list</h2>'+_list(groceries)+'</div>')
    html=('''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body style="margin:0;background:#faf9f5;color:#202e27;font:16px/1.55 -apple-system,Arial,sans-serif">
<main style="max-width:600px;padding:28px 20px;margin:0 auto;overflow-wrap:anywhere">
<div style="font:700 20px Georgia,serif;color:#ab351b">Arby</div>'''
          + ''.join(body) + '</main></body></html>')
    return '\n'.join(plain),html


class Mailer:
    def __init__(self, config=None):
        self.config=config or {}
        env=os.environ if not os.getenv('K_SERVICE') and os.getenv('ARBY_ALLOW_ENV_KEYS')=='true' else {}
        self.sender=self.config.get('EMAIL_SENDER') or env.get('EMAIL_SENDER')
        self.password=self.config.get('EMAIL_PASSWORD') or env.get('EMAIL_PASSWORD')
        self.receivers=self.config.get('EMAIL_RECEIVER') or env.get('EMAIL_RECEIVER')

    def compose(self,plan_dict):
        plain,html=render_plan(plan_dict)
        msg=EmailMessage()
        msg['Subject']='Your Arby plan · '+datetime.now().strftime('%b %d')
        msg['From']=self.sender
        msg['To']=', '.join(r.strip() for r in self.receivers.split(',') if r.strip())
        msg.set_content(plain)
        msg.add_alternative(html,subtype='html')
        return msg

    def send_detailed_plan(self,plan_dict):
        if not self.sender or not self.password or not self.receivers:
            return False
        try:
            message=self.compose(plan_dict)
            with smtplib.SMTP_SSL('smtp.gmail.com',465,context=ssl.create_default_context(),timeout=15) as sender:
                sender.login(self.sender,self.password)
                sender.send_message(message)
            return True
        except (OSError,smtplib.SMTPException,ValueError):
            return False

    def send_plan(self,summary):
        return self.send_detailed_plan({'summary_message':summary})
