"""Streamlit navigation and laboratory interaction regression checks."""
from streamlit.testing.v1 import AppTest
a=AppTest.from_file('app.py',default_timeout=120).run()
def verify(label):
    print(label, len(a.exception), flush=True)
    assert not a.exception, [(e.message,e.stack_trace) for e in a.exception]
verify('Home')
for page in a.sidebar.radio[0].options[1:]:
    a.sidebar.radio[0].set_value(page).run()
    verify(page)
a.sidebar.radio[0].set_value("Advanced Thermodynamics Laboratory").run()
for fluid in ('Oxygen','Hydrogen','Methane'):
    a.selectbox(key='thermo_fluid').set_value(fluid).run()
    verify(fluid)
    for edge in ('min','max'):
        slider=a.slider(key='thermo_T_'+fluid)
        slider.set_value(getattr(slider,edge)).run()
        verify(fluid+' '+edge)
    a.slider(key='thermo_quality').set_value(1.0).run()
    a.checkbox(key='thermo_raw').set_value(True).run()
    verify(fluid+' raw cubic')
    button=next(b for b in a.button if b.label=='Run storage simulation')
    button.click().run()
    verify(fluid+' tracking')
    assert len(a.get('plotly_chart')) == 11
a.sidebar.radio[0].set_value('Home').run()
a.button(key='home_launch_07').click().run()
verify('Home launch')
assert a.sidebar.radio[0].value=='Advanced Thermodynamics Laboratory'
